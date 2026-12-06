"""Async PostgreSQL database layer using SQLAlchemy 2.0 + asyncpg.

Automatically initializes tables when DATABASE_URL is configured and falls back
cleanly to local JSON storage when DATABASE_URL is left empty.
"""

import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import AsyncGenerator, Optional

from sqlalchemy import DateTime, JSON, String, Text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from backend.core.config import get_settings

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    pass


class UserModel(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    username: Mapped[str] = mapped_column(String(80), nullable=False)
    email: Mapped[str] = mapped_column(String(160), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    salt: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[str] = mapped_column(String(64), nullable=False)


class SessionModel(Base):
    __tablename__ = "career_sessions"

    session_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    user_id: Mapped[Optional[str]] = mapped_column(String(64), index=True, nullable=True)
    data: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


_engine: Optional[AsyncEngine] = None
_session_factory: Optional[async_sessionmaker[AsyncSession]] = None


def is_postgres_active() -> bool:
    """Return True when PostgreSQL engine is configured and initialized."""
    return _engine is not None and _session_factory is not None


async def init_db() -> bool:
    """Initialize PostgreSQL engine and create tables if DATABASE_URL is set."""
    global _engine, _session_factory

    if os.environ.get("PYTEST_CURRENT_TEST"):
        return False

    settings = get_settings()
    db_url = settings.async_database_url
    if not db_url:
        logger.info("DATABASE_URL not configured; using local JSON persistence.")
        return False

    try:
        _engine = create_async_engine(db_url, pool_pre_ping=True, echo=False)
        _session_factory = async_sessionmaker(
            _engine, class_=AsyncSession, expire_on_commit=False
        )
        async with _engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("PostgreSQL connected and tables verified.")
        return True
    except Exception as exc:
        logger.warning("PostgreSQL initialization failed (%s); using local JSON fallback.", exc)
        _engine = None
        _session_factory = None
        return False


async def close_db() -> None:
    """Dispose PostgreSQL connection pool cleanly on shutdown."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _session_factory = None


@asynccontextmanager
async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async SQLAlchemy session when PostgreSQL is active."""
    if _session_factory is None:
        raise RuntimeError("PostgreSQL is not initialized.")
    async with _session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
