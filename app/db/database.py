"""Async SQLAlchemy engine: Neon/Postgres if DATABASE_URL is set, else a SQLite file."""
import ssl

import certifi
from sqlalchemy import event
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.config import Settings
from app.db.models import Base, BotState

LOCAL_HOSTS = {None, "localhost", "127.0.0.1"}


def _postgres_engine(raw_url: str) -> tuple[AsyncEngine, str]:
    try:
        url = make_url(raw_url)
    except Exception:
        # "from None" keeps the password out of the traceback
        raise ValueError("DATABASE_URL is not a valid connection string") from None
    if url.drivername.split("+")[0] not in ("postgres", "postgresql"):
        raise ValueError("DATABASE_URL must start with postgresql://")

    # Neon adds sslmode / channel_binding options that asyncpg does not accept.
    # TLS is configured below instead, with certificate verification.
    host = url.host or url.query.get("host")
    local = host in LOCAL_HOSTS or str(host).startswith("/")
    query = {"prepared_statement_cache_size": "0"}
    if "host" in url.query:
        query["host"] = url.query["host"]
    url = url.set(drivername="postgresql+asyncpg", query=query)

    connect_args: dict = {"statement_cache_size": 0, "timeout": 15, "command_timeout": 15}
    if not local:
        context = ssl.create_default_context()
        context.load_verify_locations(certifi.where())
        connect_args["ssl"] = context

    # Neon pauses when idle, so test each pooled connection before using it.
    engine = create_async_engine(url, connect_args=connect_args, pool_pre_ping=True, pool_recycle=240)
    return engine, f"Postgres at {host}"


class Database:
    def __init__(self, settings: Settings):
        raw_url = settings.database_url.get_secret_value().strip()
        if raw_url:
            self.engine, self.description = _postgres_engine(raw_url)
        else:
            path = settings.database_file
            path.parent.mkdir(parents=True, exist_ok=True)
            self.engine = create_async_engine(f"sqlite+aiosqlite:///{path.as_posix()}")
            event.listen(self.engine.sync_engine, "connect", self._set_pragmas)
            self.description = f"SQLite file {path}"
        self.session: async_sessionmaker[AsyncSession] = async_sessionmaker(self.engine, expire_on_commit=False)

    @staticmethod
    def _set_pragmas(connection, _record) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()

    async def init(self) -> None:
        """Creates missing tables and the bot_state row (bot starts OFF)."""
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        async with self.session.begin() as session:
            if await session.get(BotState, 1) is None:
                session.add(BotState(id=1))

    async def close(self) -> None:
        await self.engine.dispose()
