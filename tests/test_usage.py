import pytest
from httpx import AsyncClient

@pytest.mark.asyncio
async def test_retrieve_current_usage_and_remaining(client: AsyncClient, create_user):
    user = await create_user(username="usage_user", credit_multiplier=1.5, monthly_allowance=300.0)

    usage_before = await client.get(f"/api/v1/users/{user['id']}/usage")
    assert usage_before.status_code == 200
    before = usage_before.json()
    assert before["configured_allowance"] == 300.0
    assert before["credit_multiplier"] == 1.5
    assert before["current_spendable_balance"] == 300.0
    assert before["total_credits_consumed"] == 0.0

    gen_res = await client.post("/api/v1/generate", json={"user_id": user["id"], "prompt": "usage check"})
    assert gen_res.status_code == 200
    charged = gen_res.json()["credits_charged"]

    usage_after = await client.get(f"/api/v1/users/{user['id']}/usage")
    after = usage_after.json()
    assert after["current_spendable_balance"] == pytest.approx(300.0 - charged)
    assert after["total_credits_consumed"] == pytest.approx(charged)

@pytest.mark.asyncio
async def test_usage_history_records(client: AsyncClient, create_user):
    user = await create_user(username="history_user", monthly_allowance=500.0)

    await client.post("/api/v1/generate", json={"user_id": user["id"], "prompt": "first"})
    await client.post("/api/v1/generate", json={"user_id": user["id"], "prompt": "second"})

    history_res = await client.get(f"/api/v1/users/{user['id']}/history")
    assert history_res.status_code == 200
    history = history_res.json()
    assert len(history) >= 4

    entry_types = {r["entry_type"] for r in history}
    assert "RESERVE" in entry_types
    assert "SETTLE" in entry_types

@pytest.mark.asyncio
async def test_usage_not_found(client: AsyncClient):
    res = await client.get("/api/v1/users/nonexistent/usage")
    assert res.status_code == 404

@pytest.mark.asyncio
async def test_history_not_found(client: AsyncClient):
    res = await client.get("/api/v1/users/nonexistent/history")
    assert res.status_code == 404

@pytest.mark.asyncio
async def test_health_check(client: AsyncClient):
    res = await client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"
