from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

class CreateUserReq(BaseModel):
    username: str = Field(
        min_length=1, 
        json_schema_extra={"example": "alice_corp"}
    )
    credit_multiplier: float = Field(default=1.0, gt=0.0)
    monthly_allowance: float = Field(default=1000.0, ge=0.0)

class UpdateQuotaReq(BaseModel):
    monthly_allowance: float = Field(..., ge=0.0)

class UpdateMultiplierReq(BaseModel):
    credit_multiplier: float = Field(..., gt=0.0)

# 1. The Base DTO holds the shared configuration and common fields
class UserBase(BaseModel):
    id: str
    username: str
    credit_multiplier: float
    monthly_allowance: float

    # Pydantic v2 config applied once at the root level! 
    # Any schema that inherits from this automatically inherits this behavior.
    model_config = ConfigDict(from_attributes=True)


# 2. Used for POST /users (Creation response)
class UserRes(UserBase):
    pass


# 3. Used for GET /users (Inspection response)
class GetUserRes(UserBase):
    created_at: datetime