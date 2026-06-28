from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import settings
from app.domains.generation.helpers import user_lock
from app.domains.identity.models import User
from app.domains.ledger.service import LedgerService
from app.domains.ledger.rules import calculate_max_estimated_cost, calculate_actual_cost, calculate_rebate
from app.shared.providers.mock import MockLLMProvider
from app.domains.generation.schemas import GenerateReq, GenerateRes

ai_provider = MockLLMProvider(
    latency=settings.MOCK_AI_LATENCY_SECONDS,
    error_rate=settings.MOCK_AI_ERROR_RATE,
)

class GenerationService:
    @staticmethod
    async def execute(db: AsyncSession, req: GenerateReq, user: User) -> GenerateRes:

        multiplier = user.credit_multiplier
        max_cost = calculate_max_estimated_cost(req.prompt, multiplier, req.max_tokens)

        async with user_lock(user.id):
            tx_id = await LedgerService.reserve_credits(db, user.id, max_cost, req.prompt)

        try:
            ai_response = await ai_provider.generate(req.prompt, req.max_tokens)
        except Exception as e:
            await LedgerService.release_failed_hold(db, user.id, tx_id, max_cost)
            raise HTTPException(status_code=502, detail=f"AI Upstream Error: {str(e)}")

        actual_cost = calculate_actual_cost(ai_response.total_tokens, multiplier)
        rebate = calculate_rebate(max_cost, actual_cost)
        await LedgerService.settle_transaction(db, user.id, tx_id, rebate, ai_response.total_tokens)

        final_balance = await LedgerService.get_balance(db, user.id)

        return GenerateRes(
            transaction_id=tx_id,
            response_text=ai_response.content,
            tokens_consumed=ai_response.total_tokens,
            credits_charged=actual_cost,
            remaining_balance=final_balance
        )
