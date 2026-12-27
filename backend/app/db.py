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
    # Neon's "-pooler" address shares connections, which breaks the lock that stops two searches at once.
    url = url.replace("-pooler.", ".", 1)
    # hide_parameters: errors must never print my data. keepalives: the lock connection is quiet during a long search.
    return create_engine(url, pool_pre_ping=True, pool_size=3, max_overflow=2, hide_parameters=True,
                         connect_args={"keepalives_idle": 30})


def get_session():
    with Session(get_engine()) as session:
        yield session
