from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.config import get_settings


@lru_cache
def get_engine():
    url = get_settings().database_url
    # Render gives postgres:// or postgresql:// links; SQLAlchemy needs the driver name.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg://" + url[len(prefix):]
    return create_engine(url, pool_pre_ping=True, pool_size=3, max_overflow=2)


def get_session():
    with Session(get_engine()) as session:
        yield session
