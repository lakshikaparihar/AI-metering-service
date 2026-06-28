import asyncio
import pytest
from httpx import AsyncClient
from app.domains.ledger.rules import calculate_max_estimated_cost
from app.domains.generation import service as generation_service

@pytest.mark.asyncio
async def test_quota_enforcement_when_insufficient_credits(client: AsyncClient, create_user):
    user = await create_user(username="poor_user", credit_multiplier=1.0, monthly_allowance=10.0)
    prompt = "This prompt is long enough to exceed the tiny allowance when estimated."
    gen_res = await client.post("/api/v1/generate", json={"user_id": user["id"], "prompt": prompt})

    assert gen_res.status_code == 402
    body = gen_res.json()
    assert body["error"] == "insufficient_funds"
    assert "exceeded" in body["message"].lower()

@pytest.mark.asyncio
async def test_quota_enforcement_after_exhausting_allowance(client: AsyncClient, create_user):
    user = await create_user(username="exhaust_user", credit_multiplier=1.0, monthly_allowance=51.0)

    first = await client.post("/api/v1/generate", json={"user_id": user["id"], "prompt": "Hi"})
    assert first.status_code == 200

    second = await client.post("/api/v1/generate", json={"user_id": user["id"], "prompt": "Hi again"})
    assert second.status_code == 402

@pytest.mark.asyncio
async def test_zero_allowance_user_rejected(client: AsyncClient, create_user):
    user = await create_user(username="zero_user", credit_multiplier=1.0, monthly_allowance=0.0)
    gen_res = await client.post("/api/v1/generate", json={"user_id": user["id"], "prompt": "x"})
    assert gen_res.status_code == 402

@pytest.mark.asyncio
async def test_user_not_found_on_generate(client: AsyncClient):
    gen_res = await client.post("/api/v1/generate", json={"user_id": "missing-id", "prompt": "hello"})
    assert gen_res.status_code == 404

@pytest.mark.asyncio
async def test_max_tokens_is_output_buffer_not_total_request_cost(client: AsyncClient, create_user):
    user = await create_user(username="max_tokens_boundary", credit_multiplier=1.0, monthly_allowance=80.0)
    prompt = (
        "This is a deliberately long paragraph. It has enough characters that the "
        "estimated input tokens, when added to a max output allowance of forty "
        "tokens, cost more than the user's remaining eighty credits."
    )

    estimated_hold = calculate_max_estimated_cost(prompt, 1.0, output_buffer=40)
    assert estimated_hold > 80.0

    gen_res = await client.post(
        "/api/v1/generate",
        json={"user_id": user["id"], "prompt": prompt, "max_tokens": 40},
    )

    assert gen_res.status_code == 402
    assert gen_res.json()["error"] == "insufficient_funds"

@pytest.mark.asyncio
async def test_update_quota_and_multiplier(client: AsyncClient, create_user):
    user = await create_user(username="admin_target", monthly_allowance=100.0, credit_multiplier=1.0)

    quota_res = await client.put(f"/api/v1/admin/users/{user['id']}/quota", json={"monthly_allowance": 750.0})
    assert quota_res.status_code == 200
    assert quota_res.json()["monthly_allowance"] == 750.0

    mult_res = await client.put(
        f"/api/v1/admin/users/{user['id']}/multiplier", json={"credit_multiplier": 2.5}
    )
    assert mult_res.status_code == 200
    assert mult_res.json()["credit_multiplier"] == 2.5

@pytest.mark.asyncio
async def test_concurrent_requests_prevent_double_spend(client: AsyncClient, create_user):
    user = await create_user(username="concurrent_user", credit_multiplier=1.0, monthly_allowance=51.0)
    prompt = "Hi"

    hold = calculate_max_estimated_cost(prompt, 1.0)
    assert hold > 50

    async def generate_once():
        return await client.post("/api/v1/generate", json={"user_id": user["id"], "prompt": prompt})

    results = await asyncio.gather(generate_once(), generate_once())
    status_codes = sorted(r.status_code for r in results)

    assert status_codes.count(200) == 1
    assert status_codes.count(402) == 1

@pytest.mark.asyncio
async def test_ai_provider_failure_releases_hold(client: AsyncClient, create_user, monkeypatch):
    class FailingProvider:
        async def generate(self, prompt: str, max_tokens: int = 50):
            raise RuntimeError("upstream timeout")

    monkeypatch.setattr(generation_service, "ai_provider", FailingProvider())

    user = await create_user(username="fail_user", credit_multiplier=1.0, monthly_allowance=500.0)
    usage_before = (await client.get(f"/api/v1/users/{user['id']}/usage")).json()

    gen_res = await client.post("/api/v1/generate", json={"user_id": user["id"], "prompt": "fail me"})
    assert gen_res.status_code == 502
    assert "AI Upstream Error" in gen_res.json()["detail"]

    usage_after = (await client.get(f"/api/v1/users/{user['id']}/usage")).json()
    assert usage_after["current_spendable_balance"] == usage_before["current_spendable_balance"]

    history = (await client.get(f"/api/v1/users/{user['id']}/history")).json()
    tx_ids = {r["transaction_id"] for r in history}
    assert len(tx_ids) == 1
    tx_records = [r for r in history if r["transaction_id"] == next(iter(tx_ids))]
    assert {r["entry_type"] for r in tx_records} == {"RESERVE", "RELEASE"}
