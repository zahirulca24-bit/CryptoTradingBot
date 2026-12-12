"""Validated settings, loaded from .env in the project root."""
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote, urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.exchange.guard import assert_demo_rest_url, assert_demo_ws_url

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8-sig",  # tolerates the BOM some Windows editors add
        extra="ignore",
        hide_input_in_errors=True,  # never echo a secret in a validation error
    )

    binance_demo_api_key: SecretStr = SecretStr("")
    binance_demo_api_secret: SecretStr = SecretStr("")
    binance_rest_url: str = "https://demo-fapi.binance.com"
    binance_ws_url: str = "wss://demo-fstream.binance.com"

    telegram_bot_token: SecretStr = SecretStr("")
    telegram_chat_id: str = ""
    dashboard_token: SecretStr = SecretStr("")

    symbol: str = "BTCUSDT,ETHUSDT,SOLUSDT,XAUUSDT"  # comma-separated
    timeframe: str = "15m"
    risk_per_trade_pct: float = Field(1.0, gt=0, le=2)
    max_leverage: int = Field(3, ge=1, le=10)
    max_daily_drawdown_pct: float = Field(3.0, gt=0, le=10)
    max_open_positions: int = Field(3, ge=1, le=5)

    database_path: str = "data/bot.db"
    database_url: SecretStr = SecretStr("")  # Postgres / Neon; empty = SQLite
    log_level: str = "INFO"

    @field_validator("binance_rest_url")
    @classmethod
    def _rest_must_be_demo(cls, value: str) -> str:
        return assert_demo_rest_url(value.strip()).rstrip("/")

    @field_validator("binance_ws_url")
    @classmethod
    def _ws_must_be_demo(cls, value: str) -> str:
        return assert_demo_ws_url(value.strip()).rstrip("/")

    @field_validator("risk_per_trade_pct", "max_daily_drawdown_pct", mode="before")
    @classmethod
    def _allow_percent_sign(cls, value):
        return value.strip().rstrip("%") if isinstance(value, str) else value

    @field_validator("symbol")
    @classmethod
    def _normalise_symbols(cls, value: str) -> str:
        """'BTCUSDT, eth' -> 'BTCUSDT,ETHUSDT'"""
        names = [n.strip().upper() for n in value.split(",") if n.strip()]
        if not names:
            raise ValueError("SYMBOL needs at least one market")
        full = [n if n.endswith("USDT") else f"{n}USDT" for n in names]
        return ",".join(dict.fromkeys(full))

    @property
    def symbols(self) -> list[str]:
        return self.symbol.split(",")

    @property
    def has_api_keys(self) -> bool:
        return bool(
            self.binance_demo_api_key.get_secret_value().strip()
            and self.binance_demo_api_secret.get_secret_value().strip()
        )

    @property
    def database_file(self) -> Path:
        path = Path(self.database_path)
        return path if path.is_absolute() else PROJECT_ROOT / path

    def secret_values(self) -> list[str]:
        secrets = (
            self.binance_demo_api_key,
            self.binance_demo_api_secret,
            self.telegram_bot_token,
            self.dashboard_token,
        )
        values = [s.get_secret_value().strip() for s in secrets if s.get_secret_value().strip()]

        url = self.database_url.get_secret_value().strip()
        if url:
            values.append(url)
            try:
                password = urlsplit(url).password
            except ValueError:
                password = None
            if password:
                values += [password, unquote(password)]
        return values


@lru_cache
def get_settings() -> Settings:
    return Settings()
