"""
Database engine and session management.

We use SQLAlchemy async engine for all application queries.
Alembic uses the synchronous engine for migrations only.
"""

from datetime import datetime
from typing import Any, AsyncGenerator
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from sqlalchemy import DateTime, func
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.config import get_settings

settings = get_settings()


def build_async_database_config(raw_url: str) -> tuple[str, dict[str, Any]]:
    """
    Normalize DATABASE_URL for SQLAlchemy asyncpg compatibility (including Supabase/Render SSL).

    - Converts `postgresql://` / `postgres://` to `postgresql+asyncpg://` when missing.
    - Translates psycopg2-style `?sslmode=require` query param into asyncpg's `ssl` connect arg.
    - Disables asyncpg statement cache automatically if PgBouncer transaction mode (`:6543`) is used.
    """
    url = (raw_url or "").strip()
    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://") :]

    parsed = urlparse(url)
    query = parse_qs(parsed.query, keep_blank_values=True)
    connect_args: dict[str, Any] = {}

    if "sslmode" in query:
        sslmode_vals = query.pop("sslmode", [])
        if sslmode_vals and sslmode_vals[0].lower() in ("require", "verify-ca", "verify-full"):
            connect_args["ssl"] = "require"
    elif "supabase.com" in (parsed.hostname or "").lower() and "ssl" not in query:
        connect_args["ssl"] = "require"

    if parsed.port == 6543:
        connect_args["statement_cache_size"] = 0

    clean_query = urlencode(query, doseq=True)
    normalized_url = urlunparse(parsed._replace(query=clean_query))
    if normalized_url.startswith("postgresql+asyncpg://"):
        connect_args.setdefault("timeout", 10)
        connect_args.setdefault("command_timeout", 15)

    return normalized_url, connect_args


def build_sync_database_url(raw_url: str) -> str:
    """Normalize SYNC_DATABASE_URL for SQLAlchemy/Alembic psycopg2 compatibility."""
    url = (raw_url or "").strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://") :]
    elif url.startswith("postgresql+asyncpg://"):
        url = "postgresql://" + url[len("postgresql+asyncpg://") :]

    parsed = urlparse(url)
    query = parse_qs(parsed.query, keep_blank_values=True)
    if "ssl" in query:
        ssl_vals = query.pop("ssl", [])
        if ssl_vals and "sslmode" not in query:
            query["sslmode"] = ["require" if ssl_vals[0].lower() in ("true", "require", "1") else ssl_vals[0]]
    elif "supabase.com" in (parsed.hostname or "").lower() and "sslmode" not in query:
        query["sslmode"] = ["require"]

    return urlunparse(parsed._replace(query=urlencode(query, doseq=True)))


async_db_url, async_connect_args = build_async_database_config(settings.DATABASE_URL)

# Async engine for FastAPI application
engine_kwargs: dict[str, Any] = {
    "echo": settings.is_development,
    "pool_pre_ping": True,
    "pool_recycle": 240,
    "connect_args": async_connect_args,
}
if not async_db_url.startswith("sqlite"):
    engine_kwargs.update(
        {
            "pool_size": 10,
            "max_overflow": 20,
            "pool_timeout": 15,
        }
    )

engine = create_async_engine(async_db_url, **engine_kwargs)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """
    All database models inherit from this base.

    Provides:
    - UUID primary key
    - created_at and updated_at timestamps (set by database)
    - Soft-delete support via deleted_at
    """
    pass


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency that yields a database session.

    Usage:
        @router.get("/")
        async def my_route(db: AsyncSession = Depends(get_db)):
            ...
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
