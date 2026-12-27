import csv
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    database_url: str
    allowed_email: str
    session_secret: str
    frontend_url: str = "http://localhost:3000"
    google_client_id: str = ""
    google_client_secret: str = ""
    llm_provider: str = "gemini"
    llm_model: str = "gemini-helium"
    llm_api_key: str = ""
    dry_run: bool = True
    autopilot: bool = False
    smtp_user: str = ""
    smtp_password: str = ""


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    # Render gives postgresql://, SQLAlchemy needs to know the driver.
    settings.database_url = settings.database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    if len(settings.session_secret) < 32:
        raise RuntimeError("SESSION_SECRET must be at least 32 characters. See .env.example")
    return settings


@lru_cache
def get_profile() -> dict:
    return yaml.safe_load((ROOT / "config/profile.yaml").read_text())


def read_companies() -> list[dict]:
    """My own list first, then the long list of boards found automatically."""
    mine = yaml.safe_load((ROOT / "config/companies.yaml").read_text())
    with open(ROOT / "config/companies_found.csv", newline="") as f:
        found = list(csv.DictReader(f))
    seen = {(c["source"], str(c["board"]).lower()) for c in mine}
    return mine + [c for c in found if (c["source"], c["board"].lower()) not in seen]
