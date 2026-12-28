"""
Database engine and session management using SQLAlchemy 2.0 and asyncpg with connection pooling.
"""
import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

from typing import AsyncGenerator
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool, AsyncAdaptedQueuePool
from config import settings

class Base(DeclarativeBase):
    pass

# When deployed on Vercel Serverless, connection pooling should be conservative or use NullPool
# Neon pooled endpoints handle the PgBouncer server-side pooling.
is_serverless = settings.ENVIRONMENT.lower() == "production"

engine = create_async_engine(
    settings.async_database_url,
    echo=False,
    pool_pre_ping=True,
    pool_recycle=300,
    poolclass=AsyncAdaptedQueuePool,
    pool_size=5,
    max_overflow=5
)

async_session_factory = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False
)
async_session = async_session_factory

async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Dependency / context session generator."""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

async def init_models():
    """Create all database tables if they do not exist."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

async def close_db():
    """Dispose of engine connections cleanly."""
    await engine.dispose()
