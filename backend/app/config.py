"""Reads settings from environment variables / .env file."""
import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    database_url: str = os.getenv(
        "DATABASE_URL", "postgresql+psycopg2://foodapp:foodapp@localhost:5432/foodapp"
    )
    secret_key: str = os.getenv("SECRET_KEY", "dev-secret-change-me")
    token_minutes: int = int(os.getenv("TOKEN_MINUTES", "480"))


settings = Settings()
