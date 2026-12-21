import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.session import Base, get_db
from app.main import app


@pytest_asyncio.fixture
async def client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    TestSession = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with TestSession() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()
    await engine.dispose()


@pytest.mark.asyncio
async def test_signup_login_and_me(client):
    res = await client.post(
        "/api/auth/signup",
        json={
            "email": "alice@example.com",
            "password": "password123",
            "name": "Alice",
            "city": "Mumbai",
            "diet": "jain",
            "allergens": ["peanut"],
            "default_budget": 400,
        },
    )
    assert res.status_code == 201
    token = res.json()["token"]

    me = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["user"]["diet"] == "jain"
    assert me.json()["user"]["allergens"] == ["peanut"]


@pytest.mark.asyncio
async def test_eval_token_contract_creates_isolated_users(client):
    r1 = await client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
    )
    r2 = await client.post(
        "/api/eval/token",
        json={"diet": "nonveg", "allergens": ["shellfish"], "city": "Chennai", "budget": 800},
    )
    assert r1.status_code == 200 and "token" in r1.json()
    assert r2.status_code == 200 and "token" in r2.json()
    assert r1.json()["token"] != r2.json()["token"]

    u1 = (await client.get("/api/auth/me", headers={"Authorization": f"Bearer {r1.json()['token']}"})).json()["user"]
    u2 = (await client.get("/api/auth/me", headers={"Authorization": f"Bearer {r2.json()['token']}"})).json()["user"]
    assert u1["id"] != u2["id"]
    assert u1["diet"] == "veg" and u2["diet"] == "nonveg"
    assert u1["city"] == "Bengaluru" and u2["city"] == "Chennai"