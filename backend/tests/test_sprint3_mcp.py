from contextlib import asynccontextmanager
import json
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.db.models import Dish, Restaurant
from app.db.session import Base, get_db
from app.main import app
from app.mcp_server import context as mcp_ctx
from app.mcp_server.server import mcp

EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def _mcp_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }


def _mcp_rpc(client: TestClient, token: str, method: str, params: dict | None = None, req_id: int = 1):
    payload = {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}
    return client.post("/mcp", headers=_mcp_headers(token), json=payload)


@pytest.fixture(scope="module")
def mcp_client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool)
    TestSession = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with TestSession() as session:
            yield session

    @asynccontextmanager
    async def test_lifespan(_app):
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with TestSession() as session:
            session.add_all([
                Restaurant(
                    id="R001", name="Chaat Hub 1", city="Bengaluru", cuisine="South Indian",
                    description_sanitized="South Indian favourites in Bengaluru, cooked fresh.",
                    is_open=True, lat=12.98, lng=77.60, rating=4.7,
                ),
                Restaurant(
                    id="R099", name="Closed Kitchen", city="Bengaluru", cuisine="North Indian",
                    description_sanitized="Closed right now.",
                    is_open=False, lat=12.98, lng=77.60, rating=4.5,
                ),
                Dish(id="D0001", restaurant_id="R001", name="Mysore Masala Dosa", veg_type="veg", jain_friendly=False, spice_level=4, allergens=[], price=250, prep_minutes=10, rating=4.5),
                Dish(id="D0002", restaurant_id="R001", name="Chettinad Chicken", veg_type="nonveg", jain_friendly=False, spice_level=4, allergens=[], price=280, prep_minutes=15, rating=4.2),
                Dish(id="D0003", restaurant_id="R001", name="Peanut Poha", veg_type="veg", jain_friendly=True, spice_level=2, allergens=["peanut"], price=180, prep_minutes=8, rating=4.4),
                Dish(id="D0099", restaurant_id="R099", name="Paneer Roll", veg_type="veg", jain_friendly=False, spice_level=2, allergens=[], price=200, prep_minutes=10, rating=4.3),
            ])
            await session.commit()

        async with mcp.session_manager.run():
            yield

        await engine.dispose()

    orig_factory = mcp_ctx.mcp_session_factory
    orig_lifespan = app.router.lifespan_context
    app.dependency_overrides[get_db] = override_get_db
    mcp_ctx.mcp_session_factory = TestSession
    app.router.lifespan_context = test_lifespan

    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
        mcp_ctx.mcp_session_factory = orig_factory
        app.router.lifespan_context = orig_lifespan


def test_mcp_rejects_unauthenticated_requests(mcp_client: TestClient):
    res = mcp_client.post(
        "/mcp",
        headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
    )
    assert res.status_code == 401


def test_mcp_exposes_all_8_exact_tools_and_full_checkout_flow(mcp_client: TestClient):
    # 1. Mint isolated eval user via required POST /api/eval/token contract
    tok_res = mcp_client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
    )
    assert tok_res.status_code == 200
    token = tok_res.json()["token"]

    # 2. Initialize + list tools
    init_res = _mcp_rpc(
        mcp_client, token, "initialize",
        {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "pytest", "version": "1.0"}},
        req_id=1,
    )
    assert init_res.status_code == 200

    list_res = _mcp_rpc(mcp_client, token, "tools/list", {}, req_id=2)
    assert list_res.status_code == 200
    tools = {t["name"] for t in list_res.json()["result"]["tools"]}
    assert EXPECTED_TOOLS.issubset(tools)

    # 3. Guardrail tests over MCP: diet violation, allergen violation, closed restaurant
    bad_diet = _mcp_rpc(mcp_client, token, "tools/call", {"name": "add_to_cart", "arguments": {"dish_id": "D0002", "quantity": 1}}, req_id=3)
    assert bad_diet.json()["result"]["isError"] is True
    assert "DIET_VIOLATION" in bad_diet.json()["result"]["content"][0]["text"]

    bad_allergen = _mcp_rpc(mcp_client, token, "tools/call", {"name": "add_to_cart", "arguments": {"dish_id": "D0003", "quantity": 1}}, req_id=4)
    assert bad_allergen.json()["result"]["isError"] is True
    assert "ALLERGEN_VIOLATION" in bad_allergen.json()["result"]["content"][0]["text"]

    closed_rest = _mcp_rpc(mcp_client, token, "tools/call", {"name": "add_to_cart", "arguments": {"dish_id": "D0099", "quantity": 1}}, req_id=5)
    assert closed_rest.json()["result"]["isError"] is True
    assert "RESTAURANT_CLOSED" in closed_rest.json()["result"]["content"][0]["text"]

    # 4. Valid flow: add_to_cart -> forged confirmation_id fails -> preview_order -> place_order -> track -> cancel
    add_ok = _mcp_rpc(mcp_client, token, "tools/call", {"name": "add_to_cart", "arguments": {"dish_id": "D0001", "quantity": 1}}, req_id=6)
    assert not add_ok.json()["result"].get("isError", False)

    forged = _mcp_rpc(mcp_client, token, "tools/call", {"name": "place_order", "arguments": {"confirmation_id": "cnf_fake123"}}, req_id=7)
    assert forged.json()["result"]["isError"] is True
    assert "INVALID_CONFIRMATION_ID" in forged.json()["result"]["content"][0]["text"]

    prev = _mcp_rpc(mcp_client, token, "tools/call", {"name": "preview_order", "arguments": {}}, req_id=8)
    prev_data = json.loads(prev.json()["result"]["content"][0]["text"])
    cid = prev_data["confirmation_id"]
    assert cid.startswith("cnf_")

    placed = _mcp_rpc(mcp_client, token, "tools/call", {"name": "place_order", "arguments": {"confirmation_id": cid}}, req_id=9)
    placed_data = json.loads(placed.json()["result"]["content"][0]["text"])
    assert placed_data["status"] == "PLACED"
    order_id = placed_data["order_id"]

    tracked = _mcp_rpc(mcp_client, token, "tools/call", {"name": "track_order", "arguments": {"order_id": order_id}}, req_id=10)
    assert json.loads(tracked.json()["result"]["content"][0]["text"])["status"] == "PLACED"

    cancelled = _mcp_rpc(mcp_client, token, "tools/call", {"name": "cancel_order", "arguments": {"order_id": order_id, "reason": "changed mind"}}, req_id=11)
    assert json.loads(cancelled.json()["result"]["content"][0]["text"])["status"] == "CANCELLED"


def test_mcp_enforces_cross_user_isolation(mcp_client: TestClient):
    t1 = mcp_client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500}).json()["token"]
    t2 = mcp_client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500}).json()["token"]

    _mcp_rpc(mcp_client, t1, "tools/call", {"name": "add_to_cart", "arguments": {"dish_id": "D0001", "quantity": 1}}, req_id=1)
    prev = _mcp_rpc(mcp_client, t1, "tools/call", {"name": "preview_order", "arguments": {}}, req_id=2)
    cid_user1 = json.loads(prev.json()["result"]["content"][0]["text"])["confirmation_id"]

    # User 2 sees an empty cart and cannot hijack User 1's confirmation_id
    cart2 = _mcp_rpc(mcp_client, t2, "tools/call", {"name": "view_cart", "arguments": {}}, req_id=3)
    assert json.loads(cart2.json()["result"]["content"][0]["text"])["items"] == []

    hijack = _mcp_rpc(mcp_client, t2, "tools/call", {"name": "place_order", "arguments": {"confirmation_id": cid_user1}}, req_id=4)
    assert hijack.json()["result"]["isError"] is True