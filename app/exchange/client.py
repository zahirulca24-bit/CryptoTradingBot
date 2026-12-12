"""Async ccxt wrapper for Binance USD-M Futures Demo Trading."""
import ccxt.async_support as ccxt

from app.config import Settings
from app.exchange.guard import assert_demo_rest_url


class GuardedBinanceUsdm(ccxt.binanceusdm):
    """Checks every outgoing HTTP request, including ones ccxt makes internally."""

    async def fetch(self, url, method="GET", headers=None, body=None):
        assert_demo_rest_url(url)
        return await super().fetch(url, method, headers, body)


class DemoFuturesClient:
    """Read-only in Phase 2. Order methods arrive in Phase 4.

    Usage:  async with DemoFuturesClient(settings) as client: ...
    """

    def __init__(self, settings: Settings):
        config = {
            "enableRateLimit": True,
            "timeout": 20_000,
            "options": {
                "adjustForTimeDifference": True,
                "recvWindow": 5000,
                "fetchMarkets": {"types": ["linear"]},  # USD-M only
                "fetchCurrencies": False,  # that endpoint lives outside demo-fapi
            },
        }
        if settings.has_api_keys:
            config["apiKey"] = settings.binance_demo_api_key.get_secret_value().strip()
            config["secret"] = settings.binance_demo_api_secret.get_secret_value().strip()

        self.exchange = GuardedBinanceUsdm(config)
        self.exchange.enable_demo_trading(True)
        self.exchange.has["fetchCurrencies"] = False
        assert_demo_rest_url(self.exchange.urls["api"]["fapiPublic"])
        assert_demo_rest_url(self.exchange.urls["api"]["fapiPrivate"])

    async def __aenter__(self) -> "DemoFuturesClient":
        return self

    async def __aexit__(self, *exc) -> None:
        await self.close()

    async def close(self) -> None:
        await self.exchange.close()

    async def sync_time(self) -> int:
        """Returns local clock minus Binance clock, in milliseconds."""
        return int(await self.exchange.load_time_difference())

    async def load_markets(self) -> None:
        await self.exchange.load_markets()

    def unified_symbol(self, market_id: str) -> str:
        """BTCUSDT -> BTC/USDT:USDT"""
        # Matched by exchange id, so TradFi perpetuals such as XAUUSDT work too.
        for market in (self.exchange.markets_by_id or {}).get(market_id, []):
            if market.get("linear") and not market.get("option"):
                return market["symbol"]
        raise ValueError(f"{market_id} is not listed on Binance demo futures")

    async def fetch_closed_candles(self, market_id: str, timeframe: str, limit: int = 100) -> list[list]:
        """[open_time_ms, open, high, low, close, volume], oldest first, closed candles only."""
        await self.load_markets()
        rows = await self.exchange.fetch_ohlcv(self.unified_symbol(market_id), timeframe, limit=limit + 1)
        now_ms = self.exchange.milliseconds() - int(self.exchange.options.get("timeDifference", 0))
        duration_ms = self.exchange.parse_timeframe(timeframe) * 1000
        return [row for row in rows if row[0] + duration_ms <= now_ms][-limit:]

    async def fetch_usdt_balance(self) -> dict[str, float]:
        balance = await self.exchange.fetch_balance()
        usdt = balance.get("USDT", {})
        return {key: float(usdt.get(key) or 0.0) for key in ("total", "free", "used")}

    async def create_listen_key(self) -> str:
        response = await self.exchange.fapiPrivatePostListenKey()
        return response["listenKey"]
