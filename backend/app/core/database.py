"""Async SQLAlchemy setup - production-ready session and base."""
from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from .config import settings


# Use postgresql+asyncpg URL; for local dev without Docker, override in .env
engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


class Base(DeclarativeBase):
    pass


async def get_db(request: Request = None):
    """Yield a session, published on ``request.state`` so the route can commit it.

    The commit belongs to ``CommitBeforeResponseRoute``, not here: FastAPI unwinds a
    ``yield`` dependency's teardown only after the response has been sent, so
    committing below would tell the client a write succeeded before it was durable.
    See ``app.core.unit_of_work``.

    The commit below therefore only runs for work this process never routed through
    that route class: a plain ``async for db in get_db()`` outside a request, or a
    router that somehow lost its ``route_class``. Keeping it means such a caller
    degrades to the old late-commit behaviour rather than silently discarding writes.

    ``request`` defaults to None so non-request callers still work; FastAPI injects
    the real ``Request`` from the annotation regardless of the default.
    """
    async with AsyncSessionLocal() as session:
        if request is not None:
            request.state.db_session = session
        try:
            yield session
            if request is None or not getattr(request.state, "db_committed", False):
                await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db():
    """Create tables. In production, use Alembic migrations."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
