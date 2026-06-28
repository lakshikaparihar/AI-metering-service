from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from app.config import settings
from app.core.errors import QuotaExceededError, UserAlreadyExistsError, UserNotFoundError
from app.shared.database import init_db

# Import Domain Routers
from app.domains.identity.router import router as identity_router
from app.domains.ledger.router import router as ledger_router
from app.domains.generation.router import router as generation_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield

app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    lifespan=lifespan,
)

# Register Global Domain Exception Handlers
@app.exception_handler(QuotaExceededError)
async def quota_exceeded_handler(request: Request, exc: QuotaExceededError):
    return JSONResponse(
        status_code=402,
        content={
            "error": "insufficient_funds",
            "message": "You have exceeded your monthly credit allowance.",
            "details":  {"current_balance": exc.current_balance, "required_credits": exc.deficit}
        }
    )

@app.exception_handler(UserNotFoundError)
async def user_not_found_handler(request: Request, exc: UserNotFoundError):
    return JSONResponse(
        status_code=404, 
        content={"error": "user_not_found", "message": "User not found"}
    )

@app.exception_handler(UserAlreadyExistsError)
async def user_already_exists_handler(request: Request, exc: UserAlreadyExistsError):
    return JSONResponse(
        status_code=409, 
        content={"error": "user_already_exists", "message": "User already exists"}
    )

# Mount Domain Routers
app.include_router(identity_router, prefix=f"{settings.API_V1_STR}/admin/users", tags=["Identity & Admin"])
app.include_router(ledger_router, prefix=f"{settings.API_V1_STR}/users", tags=["Ledger & Usage"])
app.include_router(generation_router, prefix=f"{settings.API_V1_STR}/generate", tags=["Generation"])

@app.get("/health", tags=["System"])
async def health_check():
    return {"status": "ok", "engine": settings.DATABASE_URL.split(":", 1)[0]}
