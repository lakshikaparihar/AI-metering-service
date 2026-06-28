from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.domains.identity.models import User
from app.shared.deps import get_db, get_path_user
from app.domains.identity.schemas import CreateUserReq, GetUserRes, UpdateQuotaReq, UpdateMultiplierReq, UserRes
from app.domains.identity.service import IdentityService

router = APIRouter()

@router.post("", response_model=UserRes, status_code=201)
async def create_user(req: CreateUserReq, db: AsyncSession = Depends(get_db)):
    return await IdentityService.create_user(db, req)

@router.put("/{user_id}/quota", response_model=UserRes)
async def update_quota(
    req: UpdateQuotaReq,
    user: User = Depends(get_path_user),
    db: AsyncSession = Depends(get_db)
):
    return await IdentityService.update_quota(db, user, req.monthly_allowance)


@router.put("/{user_id}/multiplier", response_model=UserRes)
async def update_multiplier(
    req: UpdateMultiplierReq, 
    user: User = Depends(get_path_user),
    db: AsyncSession = Depends(get_db)
):
    return await IdentityService.update_multiplier(db, user, req.credit_multiplier)

@router.get("", response_model=list[GetUserRes])
async def list_users(
    username: str | None = Query(
        default=None, 
        description="Search by partial username (case-insensitive)"
    ),
    db: AsyncSession = Depends(get_db)
):
    return await IdentityService.list_users(db, username)