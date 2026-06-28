from pydantic import BaseModel, Field

class GenerateReq(BaseModel):
    user_id: str
    prompt: str = Field(
        ..., 
        min_length=1, 
        json_schema_extra={"example": "Explain quantum computing in one sentence."}
    )
    max_tokens: int = Field(
        default=50, 
        ge=1, 
        le=4096, 
        description="Maximum output tokens the client authorizes for this hold."
    )
    
class GenerateRes(BaseModel):
    transaction_id: str
    response_text: str
    tokens_consumed: int
    credits_charged: float
    remaining_balance: float
