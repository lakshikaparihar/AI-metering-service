from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.domains.identity.models import User
from app.shared.deps import get_db, get_path_user
from app.domains.identity.service import IdentityService
from app.domains.ledger.service import LedgerService
from app.domains.ledger.schemas import UsageStatsRes, LedgerRecordRes

router = APIRouter()

@router.get("/{user_id}/usage", response_model=UsageStatsRes)
async def get_user_usage(user: User = Depends(get_path_user), db: AsyncSession = Depends(get_db)):
    """Fetches the current usage stats for a given user."""
    stats = await LedgerService.get_usage_summary(db, user)
    
    return UsageStatsRes(
        user_id=user.id,
        configured_allowance=user.monthly_allowance,
        credit_multiplier=user.credit_multiplier,
        current_spendable_balance=stats["balance"],
        total_credits_consumed=stats["total_consumed"]
    )

@router.get("/{user_id}/history", response_model=list[LedgerRecordRes])
async def get_ledger_history(
    user: User = Depends(get_path_user),
    db: AsyncSession = Depends(get_db)
):
    # 2. Fetch deterministic history
    return await LedgerService.get_history(db, user.id)