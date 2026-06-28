from pydantic import BaseModel
from datetime import datetime

class UsageStatsRes(BaseModel):
    user_id: str
    configured_allowance: float
    credit_multiplier: float
    current_spendable_balance: float
    total_credits_consumed: float

class LedgerRecordRes(BaseModel):
    id: str
    transaction_id: str
    entry_type: str
    amount: float
    raw_tokens: int | None
    description: str
    created_at: datetime

    class Config:
        from_attributes = True