import pytest
from httpx import AsyncClient
from app.domains.ledger.rules import calculate_max_estimated_cost
from app.domains.generation import service as generation_service

@pytest.mark.asyncio
async def test_successful_generation_and_usage_recording(client: AsyncClient, create_user):
    bob = await create_user(username="bob_enterprise", credit_multiplier=2.0, monthly_allowance=500.0)
    bob_id = bob["id"]

    prompt = "Write a test prompt."
    gen_res = await client.post("/api/v1/generate", json={"user_id": bob_id, "prompt": prompt})

    assert gen_res.status_code == 200
    data = gen_res.json()

    assert data["transaction_id"].startswith("tx_")
    assert len(data["response_text"]) > 0
    assert data["tokens_consumed"] > 0

    expected_cost = data["tokens_consumed"] * 2.0
    assert data["credits_charged"] == expected_cost
    assert data["remaining_balance"] == pytest.approx(500.0 - expected_cost)

    history_res = await client.get(f"/api/v1/users/{bob_id}/history")
    history = history_res.json()
    tx_records = [r for r in history if r["transaction_id"] == data["transaction_id"]]
    assert len(tx_records) == 2
    assert {r["entry_type"] for r in tx_records} == {"RESERVE", "SETTLE"}

@pytest.mark.asyncio
async def test_credit_calculation_with_multiplier(client: AsyncClient, create_user):
    user = await create_user(username="multiplier_user", credit_multiplier=3.0, monthly_allowance=1000.0)
    gen_res = await client.post("/api/v1/generate", json={"user_id": user["id"], "prompt": "Hello world"})
    data = gen_res.json()
    assert data["credits_charged"] == data["tokens_consumed"] * 3.0

@pytest.mark.asyncio
async def test_different_users_different_quota_and_multiplier(client: AsyncClient, create_user):
    alice = await create_user(username="alice", credit_multiplier=1.0, monthly_allowance=200.0)
    bob = await create_user(username="bob", credit_multiplier=2.5, monthly_allowance=800.0)

    alice_res = await client.post("/api/v1/generate", json={"user_id": alice["id"], "prompt": "Short"})
    bob_res = await client.post("/api/v1/generate", json={"user_id": bob["id"], "prompt": "Short"})

    alice_data = alice_res.json()
    bob_data = bob_res.json()

    assert alice_data["credits_charged"] == alice_data["tokens_consumed"] * 1.0
    assert bob_data["credits_charged"] == bob_data["tokens_consumed"] * 2.5

    alice_usage = (await client.get(f"/api/v1/users/{alice['id']}/usage")).json()
    bob_usage = (await client.get(f"/api/v1/users/{bob['id']}/usage")).json()

    assert alice_usage["credit_multiplier"] == 1.0
    assert bob_usage["credit_multiplier"] == 2.5
    assert alice_usage["configured_allowance"] == 200.0
    assert bob_usage["configured_allowance"] == 800.0

@pytest.mark.asyncio
async def test_estimate_vs_actual_rebate(client: AsyncClient, create_user, monkeypatch):
    from app.shared.providers.base import AIResponse

    class LowTokenProvider:
        async def generate(self, prompt: str, max_tokens: int = 50) -> AIResponse:
            return AIResponse(
                content="short",
                prompt_tokens=5,
                completion_tokens=7,
                total_tokens=12,
            )

    monkeypatch.setattr(generation_service, "ai_provider", LowTokenProvider())

    user = await create_user(username="rebate_user", credit_multiplier=1.5, monthly_allowance=500.0)
    prompt = "Write a poem"
    hold = calculate_max_estimated_cost(prompt, 1.5)

    gen_res = await client.post("/api/v1/generate", json={"user_id": user["id"], "prompt": prompt})
    assert gen_res.status_code == 200
    data = gen_res.json()

    actual_cost = 12 * 1.5
    assert data["credits_charged"] == actual_cost
    assert data["remaining_balance"] == pytest.approx(500.0 - actual_cost)

    history = (await client.get(f"/api/v1/users/{user['id']}/history")).json()
    tx_records = [r for r in history if r["transaction_id"] == data["transaction_id"]]
    reserve = next(r for r in tx_records if r["entry_type"] == "RESERVE")
    settle = next(r for r in tx_records if r["entry_type"] == "SETTLE")

    assert reserve["amount"] == pytest.approx(-hold)
    assert settle["amount"] == pytest.approx(hold - actual_cost)

@pytest.mark.asyncio
async def test_actual_usage_exceeds_estimate_charges_extra(client: AsyncClient, create_user, monkeypatch):
    from app.shared.providers.base import AIResponse

    class HighTokenProvider:
        async def generate(self, prompt: str, max_tokens: int = 50) -> AIResponse:
            return AIResponse(
                content="long output",
                prompt_tokens=10,
                completion_tokens=190,
                total_tokens=200,
            )

    monkeypatch.setattr(generation_service, "ai_provider", HighTokenProvider())

    user = await create_user(username="overrun_user", credit_multiplier=1.0, monthly_allowance=500.0)
    gen_res = await client.post("/api/v1/generate", json={"user_id": user["id"], "prompt": "Go"})
    assert gen_res.status_code == 200
    data = gen_res.json()

    assert data["credits_charged"] == 200.0
    assert data["remaining_balance"] == pytest.approx(300.0)

@pytest.mark.asyncio
async def test_multiplier_snapshot_after_admin_change(client: AsyncClient, create_user, monkeypatch):
    from app.shared.providers.base import AIResponse
    import asyncio

    class SlowProvider:
        async def generate(self, prompt: str, max_tokens: int = 50) -> AIResponse:
            await asyncio.sleep(0.05)
            return AIResponse(content="ok", prompt_tokens=4, completion_tokens=6, total_tokens=10)

    monkeypatch.setattr(generation_service, "ai_provider", SlowProvider())

    user = await create_user(username="snapshot_user", credit_multiplier=1.0, monthly_allowance=500.0)

    import asyncio as aio

    async def generate_and_update_multiplier():
        gen_task = aio.create_task(
            client.post("/api/v1/generate", json={"user_id": user["id"], "prompt": "test snapshot"})
        )
        await aio.sleep(0.01)
        await client.put(f"/api/v1/admin/users/{user['id']}/multiplier", json={"credit_multiplier": 5.0})
        return await gen_task

    gen_res = await generate_and_update_multiplier()
    assert gen_res.status_code == 200
    data = gen_res.json()

    # Settlement uses multiplier snapshotted at request start (1.0), not the later 5.0.
    assert data["credits_charged"] == 10.0
