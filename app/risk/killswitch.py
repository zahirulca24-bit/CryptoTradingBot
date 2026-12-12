from __future__ import annotations

from datetime import datetime, timezone


def get_trading_day_key(now: datetime | None = None) -> str:
    """
    Trading day starts at 00:00 UTC (06:00 AM Dhaka time, UTC+6).
    Returns YYYY-MM-DD in UTC.
    """
    dt = now or datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d")


class DailyKillSwitch:
    def __init__(self, max_daily_drawdown_pct: float = 0.03) -> None:
        self.max_daily_drawdown_pct = max_daily_drawdown_pct
        self.trading_day: str | None = None
        self.day_start_equity: float = 0.0
        self.triggered: bool = False
        self.reason: str = ""

    def sync_day(self, current_equity: float, now: datetime | None = None) -> None:
        day_key = get_trading_day_key(now)
        if self.trading_day != day_key:
            self.trading_day = day_key
            self.day_start_equity = current_equity
            self.triggered = False
            self.reason = ""

    def check(self, current_equity: float, now: datetime | None = None) -> tuple[bool, str]:
        """Returns (is_triggered, reason)."""
        self.sync_day(current_equity, now)

        if self.triggered:
            return True, self.reason

        if self.day_start_equity <= 0:
            return False, "OK"

        drawdown = (self.day_start_equity - current_equity) / self.day_start_equity
        if drawdown >= self.max_daily_drawdown_pct:
            self.triggered = True
            self.reason = (
                f"Daily drawdown limit hit: {drawdown * 100:.2f}% "
                f">= {self.max_daily_drawdown_pct * 100:.2f}%"
            )
            return True, self.reason

        return False, "OK"
