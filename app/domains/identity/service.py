from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.core.errors import UserAlreadyExistsError, UserNotFoundError
from app.domains.identity.models import User
from app.domains.identity.schemas import CreateUserReq

class IdentityService:
    @staticmethod
    async def create_user(db: AsyncSession, req: CreateUserReq) -> User:
        user = User(**req.model_dump())
        db.add(user)
        try:
            await db.commit()
            await db.refresh(user)
            return user
        except IntegrityError:
            await db.rollback()
            raise UserAlreadyExistsError()

    @staticmethod
    async def get_user(db: AsyncSession, user_id: str) -> User:
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()

        if not user:
            raise UserNotFoundError()

        return user
    
    @staticmethod
    async def list_users(db: AsyncSession, username: str | None = None) -> list[User]:
        stmt = select(User)
        
        if username:
            # "%" is the SQL wildcard for "match anything before or after"
            stmt = stmt.where(User.username.ilike(f"%{username}%"))
            
        result = await db.execute(stmt)
        return list(result.scalars().all())
    
    @staticmethod
    async def update_quota(db: AsyncSession, user: User, new_allowance: float) -> User:
        user.monthly_allowance = new_allowance
        await db.commit()
        await db.refresh(user)
        return user

    @staticmethod
    async def update_multiplier(db: AsyncSession, user: User, new_multiplier: float) -> User:
        user.credit_multiplier = new_multiplier
        await db.commit()
        await db.refresh(user)
        return user