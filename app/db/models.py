"""Database tables. Money is stored as text to keep Decimal precision."""
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator


class DecimalText(TypeDecorator):
    impl = String(40)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else str(Decimal(str(value)))

    def process_result_value(self, value, dialect):
        return None if value is None else Decimal(value)


class UTCDateTime(TypeDecorator):
    """SQLite drops timezones, so store naive UTC and return aware UTC."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Naive datetime: pass a timezone-aware value")
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        return None if value is None else value.replace(tzinfo=timezone.utc)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Trade(Base):
    __tablename__ = "trades"
    # One decision per strategy, symbol and candle: blocks duplicate entries.
    __table_args__ = (UniqueConstraint("symbol", "strategy", "signal_candle_time"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    symbol: Mapped[str] = mapped_column(String(20), index=True)
    strategy: Mapped[str] = mapped_column(String(40))
    signal_candle_time: Mapped[datetime] = mapped_column(UTCDateTime)
    side: Mapped[str] = mapped_column(String(5))  # LONG / SHORT
    status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True)
    quantity: Mapped[Decimal] = mapped_column(DecimalText)
    entry_price: Mapped[Decimal | None] = mapped_column(DecimalText)
    exit_price: Mapped[Decimal | None] = mapped_column(DecimalText)
    stop_price: Mapped[Decimal | None] = mapped_column(DecimalText)
    take_profit_price: Mapped[Decimal | None] = mapped_column(DecimalText)
    realized_pnl: Mapped[Decimal | None] = mapped_column(DecimalText)
    fees: Mapped[Decimal | None] = mapped_column(DecimalText)
    funding: Mapped[Decimal | None] = mapped_column(DecimalText)
    note: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    orders: Mapped[list["Order"]] = relationship(back_populates="trade")


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trade_id: Mapped[int | None] = mapped_column(ForeignKey("trades.id"), index=True)
    client_order_id: Mapped[str] = mapped_column(String(36), unique=True)
    exchange_order_id: Mapped[str | None] = mapped_column(String(40), index=True)
    is_algo: Mapped[bool] = mapped_column(Boolean, default=False)  # stop / take-profit
    order_type: Mapped[str] = mapped_column(String(24))
    side: Mapped[str] = mapped_column(String(4))  # BUY / SELL
    status: Mapped[str] = mapped_column(String(20), default="NEW", index=True)
    quantity: Mapped[Decimal | None] = mapped_column(DecimalText)
    trigger_price: Mapped[Decimal | None] = mapped_column(DecimalText)
    filled_quantity: Mapped[Decimal | None] = mapped_column(DecimalText)
    average_price: Mapped[Decimal | None] = mapped_column(DecimalText)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)

    trade: Mapped[Trade | None] = relationship(back_populates="orders")


class BotState(Base):
    """Single row (id = 1) that survives restarts."""

    __tablename__ = "bot_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    is_running: Mapped[bool] = mapped_column(Boolean, default=False)
    kill_switch_active: Mapped[bool] = mapped_column(Boolean, default=False)
    kill_switch_day: Mapped[date | None] = mapped_column(Date)
    kill_switch_reason: Mapped[str | None] = mapped_column(String(300))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class DailyStat(Base):
    __tablename__ = "daily_stats"

    day: Mapped[date] = mapped_column(Date, primary_key=True)  # UTC day
    start_equity: Mapped[Decimal] = mapped_column(DecimalText)
    end_equity: Mapped[Decimal | None] = mapped_column(DecimalText)
    realized_pnl: Mapped[Decimal] = mapped_column(DecimalText, default=Decimal("0"))
    fees: Mapped[Decimal] = mapped_column(DecimalText, default=Decimal("0"))
    trade_count: Mapped[int] = mapped_column(Integer, default=0)
    max_drawdown_pct: Mapped[float] = mapped_column(default=0.0)
