from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from app.config import settings


def _normalize_db_url(raw_url: str) -> tuple[str, dict]:
    """Convert standard postgres:// URLs for asyncpg and strip sslmode query params."""
    connect_args: dict = {}
    url = raw_url

    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+asyncpg://", 1)
    elif url.startswith("postgresql://") and "+asyncpg" not in url:
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)

    if url.startswith("postgresql+asyncpg://"):
        parsed = urlparse(url)
        query = dict(parse_qsl(parsed.query))
        if query.pop("sslmode", None) in ("require", "verify-ca", "verify-full"):
            connect_args["ssl"] = True
        query.pop("channel_binding", None)
        url = urlunparse(parsed._replace(query=urlencode(query)))

    return url, connect_args


db_url, db_connect_args = _normalize_db_url(settings.database_url)

engine = create_async_engine(
    db_url,
    connect_args=db_connect_args,
    pool_pre_ping=True,
    echo=False,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


async def init_db():
    from app.db import models  # noqa: F401
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)