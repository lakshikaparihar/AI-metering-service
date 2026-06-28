from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.shared.deps import get_db
from app.domains.identity.service import IdentityService
from app.domains.generation.schemas import GenerateReq, GenerateRes
from app.domains.generation.service import GenerationService

router = APIRouter()

@router.post("", response_model=GenerateRes)
async def submit_prompt(req: GenerateReq, db: AsyncSession = Depends(get_db)):
    user = await IdentityService.get_user(db, req.user_id)
    return await GenerationService.execute(db, req, user)
