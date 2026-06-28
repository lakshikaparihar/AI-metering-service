import os
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    PROJECT_NAME: str = "AI Metering Service"
    API_V1_STR: str = "/api/v1"
    
    # Defaults to local SQLite WAL file for zero-friction review
    DATABASE_URL: str = "sqlite+aiosqlite:///./ledger.db"
    
    # AI Provider Mock Settings
    MOCK_AI_LATENCY_SECONDS: float = 1.5
    MOCK_AI_ERROR_RATE: float = 0.0  # Set to e.g. 0.2 to test 20% random AI failures

    class Config:
        case_sensitive = True
        env_file = ".env"

settings = Settings()