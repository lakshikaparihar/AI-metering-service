import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.pool import StaticPool
from app.main import app
from app.shared.database import Base
from app.shared.deps import get_db
from app.shared.providers.mock import MockLLMProvider
from app.domains.generation import service as generation_service

TEST_DATABASE_URL = "sqlite+aiosqlite://"
test_engine = create_async_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)

async def override_get_db():
    async with TestingSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

app.dependency_overrides[get_db] = override_get_db

@pytest.fixture(autouse=True)
async def setup_test_db():
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

@pytest.fixture(autouse=True)
def fast_ai_provider():
    generation_service.ai_provider = MockLLMProvider(latency=0.01, error_rate=0.0)

@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac

@pytest.fixture
async def create_user(client: AsyncClient):
    async def _create(**kwargs):
        payload = {
            "username": kwargs.pop("username", "test_user"),
            "credit_multiplier": kwargs.pop("credit_multiplier", 1.0),
            "monthly_allowance": kwargs.pop("monthly_allowance", 500.0),
            **kwargs,
        }
        res = await client.post("/api/v1/admin/users", json=payload)
        assert res.status_code == 201
        return res.json()
    return _create
