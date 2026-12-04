from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


_url = get_settings().database_url
IS_SQLITE = _url.startswith("sqlite")
# SQLite is the zero-install option for demos and Codespaces; PostgreSQL stays the production database.
engine = create_engine(_url, pool_pre_ping=True, connect_args={"check_same_thread": False} if IS_SQLITE else {})

if IS_SQLITE:
    @event.listens_for(engine, "connect")
    def _sqlite_foreign_keys(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")  # needed for ON DELETE CASCADE
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
