import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import desc, select, func
from app.domains.ledger.models import LedgerEntry, EntryType
from app.domains.identity.models import User
from app.core.errors import QuotaExceededError

class LedgerService:
    @staticmethod
    async def get_balance(db: AsyncSession, user_id: str) -> float:
        user_query = await db.execute(select(User.monthly_allowance).where(User.id == user_id))
        base_allowance = user_query.scalar() or 0.0

        ledger_query = await db.execute(
            select(func.sum(LedgerEntry.amount)).where(LedgerEntry.user_id == user_id)
        )
        ledger_sum = ledger_query.scalar() or 0.0
        return base_allowance + ledger_sum

    @staticmethod
    async def reserve_credits(db: AsyncSession, user_id: str, est_cost: float, prompt: str) -> str:
        await db.execute(select(User.id).where(User.id == user_id).with_for_update())

        current_balance = await LedgerService.get_balance(db, user_id)
        if current_balance < est_cost:
            raise QuotaExceededError(current_balance=current_balance, deficit=est_cost - current_balance)

        tx_id = f"tx_{uuid.uuid4().hex[:8]}"
        entry = LedgerEntry(
            user_id=user_id,
            transaction_id=tx_id,
            entry_type=EntryType.RESERVE.value,
            amount=-est_cost,
            description=f"Pre-flight hold for prompt: '{prompt[:15]}...'"
        )
        db.add(entry)
        await db.flush()
        await db.commit()
        return tx_id

    @staticmethod
    async def settle_transaction(db: AsyncSession, user_id: str, tx_id: str, rebate: float, tokens: int):
        entry = LedgerEntry(
            user_id=user_id,
            transaction_id=tx_id,
            entry_type=EntryType.SETTLE.value,
            amount=rebate,
            raw_tokens=tokens,
            description="Post-flight rebate settlement"
        )
        db.add(entry)
        await db.flush()

    @staticmethod
    async def release_failed_hold(db: AsyncSession, user_id: str, tx_id: str, held_amount: float):
        entry = LedgerEntry(
            user_id=user_id,
            transaction_id=tx_id,
            entry_type=EntryType.RELEASE.value,
            amount=held_amount,
            description="Refund due to upstream AI provider failure"
        )
        db.add(entry)
        await db.flush()
        await db.commit()

    @staticmethod
    async def get_history(db: AsyncSession, user_id: str) -> list[LedgerEntry]:
        stmt = (
            select(LedgerEntry)
            .where(LedgerEntry.user_id == user_id)
            .order_by(desc(LedgerEntry.created_at), desc(LedgerEntry.id))
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())
    
    @staticmethod
    async def get_usage_summary(db: AsyncSession, user: User) -> dict:
        """Calculates exact usage metrics directly from the immutable ledger."""
        balance = await LedgerService.get_balance(db, user.id)

        return {
            "balance": balance,
            "total_consumed": user.monthly_allowance - balance
        }
