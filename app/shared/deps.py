# FastAPI Dependencies
from collections.abc import AsyncGenerator
from fastapi import Depends, Path
from sqlalchemy.ext.asyncio import AsyncSession
from app.domains.identity.models import User
from app.domains.identity.service import IdentityService
from app.shared.database import AsyncSessionLocal

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

async def get_path_user(
    user_id: str = Path(..., description="The UUID of the target user"),
    db: AsyncSession = Depends(get_db)
) -> User:
    """FastAPI Dependency: Fetches user from URL path and guarantees existence."""
    return await IdentityService.get_user(db, user_id)