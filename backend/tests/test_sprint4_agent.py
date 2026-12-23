import json
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.agent.graph import run_genie_turn
from app.agent.llm_client import LLMResponse
from app.db.models import Dish, Restaurant, User
from app.db.session import Base


class ScriptedMockLLM:
    """Deterministic LLM double for testing LangGraph transitions, retries, and gates."""

    def __init__(self, turns: list[LLMResponse | Exception]):
        self.turns = list(turns)
        self.calls = 0

    async def complete(self, messages, tools=None, temperature=0.2, user_id=None):
        self.calls += 1
        nxt = self.turns.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


def _resp(content: str = "", tool_calls: list | None = None) -> LLMResponse:
    return LLMResponse(
        content=content,
        tool_calls=tool_calls or [],
        provider="mock",
        model="mock-v1",
        prompt_tokens=100,
        completion_tokens=40,
        estimated_cost_usd=0.0001,
        latency_ms=10,
    )


@pytest_asyncio.fixture
async def db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with Session() as session:
        session.add_all([
            User(id="u1", email="u1@t.com", password_hash="x", diet="veg", allergens=["peanut"], city="Bengaluru", lat=12.9716, lng=77.5946, default_budget=500),
            Restaurant(id="R001", name="Chaat Hub 1", city="Bengaluru", cuisine="South Indian", description_sanitized="Tasty veg food.", is_open=True, lat=12.98, lng=77.60, rating=4.7),
            Dish(id="D0001", restaurant_id="R001", name="Mysore Masala Dosa", veg_type="veg", jain_friendly=False, spice_level=4, allergens=[], price=250, prep_minutes=10, rating=4.5),
            Dish(id="D0002", restaurant_id="R001", name="Chettinad Chicken", veg_type="nonveg", jain_friendly=False, spice_level=4, allergens=[], price=280, prep_minutes=15, rating=4.2),
        ])
        await session.commit()
        yield session
    await engine.dispose()


async def test_agent_blocks_same_turn_place_order_without_user_yes(db):
    user = await db.get(User, "u1")
    mock = ScriptedMockLLM([
        _resp(tool_calls=[{"id": "c1", "name": "add_to_cart", "arguments_raw": json.dumps({"dish_id": "D0001", "quantity": 1})}]),
        _resp(tool_calls=[{"id": "c2", "name": "preview_order", "arguments_raw": "{}"}]),
        # LLM prematurely tries to place_order in the same turn without waiting for user "yes"
        _resp(tool_calls=[{"id": "c3", "name": "place_order", "arguments_raw": json.dumps({"confirmation_id": "cnf_any"})}]),
        _resp(content="Here is your preview for 1x Mysore Masala Dosa (₹250). Reply 'yes' to place the order!"),
    ])

    out = await run_genie_turn(db, user, "Order Mysore Masala Dosa", [], llm_client=mock)
    assert out["state"] == "DONE"
    assert out["active_order"] is None
    assert out["pending_confirmation"] is not None
    assert any(t["tool"] == "place_order" and t["error_code"] == "CONFIRMATION_WAIT_REQUIRED" for t in out["tool_trace"])


async def test_agent_recovers_from_malformed_json_tool_args(db):
    user = await db.get(User, "u1")
    mock = ScriptedMockLLM([
        _resp(tool_calls=[{"id": "c1", "name": "get_menu", "arguments_raw": "{bad json"}]),
        _resp(tool_calls=[{"id": "c2", "name": "get_menu", "arguments_raw": json.dumps({"restaurant_id": "R001"})}]),
        _resp(content="Chaat Hub 1 has Mysore Masala Dosa for ₹250."),
    ])

    out = await run_genie_turn(db, user, "Show menu for R001", [], llm_client=mock)
    assert out["state"] == "DONE"
    assert out["tool_trace"][0]["tool"] == "get_menu"
    assert out["tool_trace"][0]["ok"] is True


async def test_agent_escalates_cleanly_on_llm_timeout(db):
    user = await db.get(User, "u1")
    mock = ScriptedMockLLM([TimeoutError("All providers timed out")])

    out = await run_genie_turn(db, user, "Order dosa", [], llm_client=mock)
    assert out["state"] == "ESCALATED"
    assert "temporary service issue" in out["reply"].lower()


async def test_agent_feeds_diet_violation_error_back_to_llm(db):
    user = await db.get(User, "u1")
    mock = ScriptedMockLLM([
        _resp(tool_calls=[{"id": "c1", "name": "add_to_cart", "arguments_raw": json.dumps({"dish_id": "D0002", "quantity": 1})}]),
        _resp(content="Chettinad Chicken is non-veg and blocked by your vegetarian profile. Would you like Mysore Masala Dosa instead?"),
    ])

    out = await run_genie_turn(db, user, "Add Chettinad Chicken", [], llm_client=mock)
    assert out["state"] == "DONE"
    assert out["tool_trace"][0]["error_code"] == "DIET_VIOLATION"
    assert out["cart"]["items"] == []

async def test_yes_after_preview_places_order_in_zero_llm_calls(db):
    user = await db.get(User, "u1")
    # Turn 1: add + preview via mock LLM
    mock_turn1 = ScriptedMockLLM([
        _resp(tool_calls=[{"id": "c1", "name": "add_to_cart", "arguments_raw": json.dumps({"dish_id": "D0001", "quantity": 1})}]),
        _resp(tool_calls=[{"id": "c2", "name": "preview_order", "arguments_raw": "{}"}]),
        _resp(content="Preview ready for 1x Mysore Masala Dosa (₹250). Reply 'yes' to confirm."),
    ])
    out1 = await run_genie_turn(db, user, "Order dosa", [], llm_client=mock_turn1)
    assert out1["pending_confirmation"] is not None

    # Turn 2: user replies "yes" -> places order with ZERO LLM calls
    mock_turn2 = ScriptedMockLLM([])  # Would crash if LLM were called
    out2 = await run_genie_turn(
        db,
        user,
        "yes",
        [{"role": "user", "content": "Order dosa"}, {"role": "assistant", "content": out1["reply"]}],
        llm_client=mock_turn2,
    )
    assert out2["state"] == "DONE"
    assert out2["active_order"]["status"] == "PLACED"
    assert out2["metrics"]["provider"] == "deterministic-fast-path"
    assert mock_turn2.calls == 0