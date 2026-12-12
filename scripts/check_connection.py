"""Phase 2 smoke test. Places no orders. Writes logs/connection_report.md."""
import asyncio
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import websockets  # noqa: E402

from app.config import Settings, get_settings  # noqa: E402
from app.db.database import Database  # noqa: E402
from app.exchange.client import DemoFuturesClient  # noqa: E402
from app.exchange.guard import LiveUrlError, assert_demo_rest_url, assert_demo_ws_url  # noqa: E402
from app.logging_setup import setup_logging  # noqa: E402

log = logging.getLogger("check")
results: list[tuple[str, str, str]] = []
masker = None


def record(status: str, name: str, detail: str) -> None:
    detail = masker.mask(detail) if masker else detail
    results.append((status, name, detail))
    log.info("[%s] %s: %s", status, name, detail)


async def step(name: str, action, warn_only: bool = False) -> bool:
    try:
        record("PASS", name, await action())
        return True
    except Exception as exc:  # report every failure, then carry on
        record("WARN" if warn_only else "FAIL", name, f"{type(exc).__name__}: {exc}"[:300])
        return False


async def check_guard() -> str:
    cases = [
        (assert_demo_rest_url, "https://fapi.binance.com/fapi/v1/time"),
        (assert_demo_rest_url, "http://demo-fapi.binance.com"),
        (assert_demo_rest_url, "https://demo-fapi.binance.com.example.com"),
        (assert_demo_rest_url, "https://demo-fapi.binance.com@fapi.binance.com"),
        (assert_demo_ws_url, "wss://fstream.binance.com/market/ws"),
    ]
    for check, url in cases:
        try:
            check(url)
        except LiveUrlError:
            continue
        raise AssertionError(f"Guard accepted {url}")
    try:
        Settings(binance_rest_url="https://fapi.binance.com")
    except ValueError:
        return f"{len(cases)} bad URLs and a live settings value were rejected"
    raise AssertionError("Settings accepted a live URL")


async def read_stream(url: str, timeout: float = 30.0) -> str:
    assert_demo_ws_url(url)
    async with websockets.connect(url, open_timeout=timeout, happy_eyeballs_delay=0.25) as socket:
        message = json.loads(await asyncio.wait_for(socket.recv(), timeout))
    if "e" not in message and "s" not in message:
        raise RuntimeError(f"Unexpected message: {str(message)[:120]}")
    return f"received {message.get('e', 'data')} for {message.get('s', '?')}"


async def main() -> int:
    global masker
    try:
        settings = get_settings()
    except ValueError as exc:
        print(f"[FAIL] Settings in .env are invalid:\n{exc}")
        return 1
    masker = setup_logging(ROOT / "logs", settings.secret_values(), settings.log_level)

    env_state = "found" if (ROOT / ".env").exists() else "missing (using defaults)"
    keys_state = "API keys set" if settings.has_api_keys else "API keys empty"
    record("PASS", "Settings", f".env {env_state}, {keys_state}")
    await step("Demo URL guard", check_guard)

    async def database() -> str:
        db = Database(settings)
        try:
            await db.init()
        finally:
            await db.close()
        return f"ready: {db.description}"

    await step("Database", database)

    async with DemoFuturesClient(settings) as client:

        async def clock() -> str:
            offset = await client.sync_time()
            note = " - sync the Windows clock" if abs(offset) > 1000 else ""
            return f"local minus server = {offset} ms{note}"

        async def candles(symbol: str) -> str:
            rows = await client.fetch_closed_candles(symbol, settings.timeframe, limit=50)
            if not rows:
                raise RuntimeError("No closed candles returned")
            opened = datetime.fromtimestamp(rows[-1][0] / 1000, timezone.utc)
            return f"{len(rows)} closed candles, last opened {opened:%Y-%m-%d %H:%M} UTC, close {rows[-1][4]}"

        async def balance() -> str:
            if not settings.has_api_keys:
                raise RuntimeError("Add your demo API key and secret to .env")
            b = await client.fetch_usdt_balance()
            return f"USDT total {b['total']:.2f}, free {b['free']:.2f}"

        await step("REST server time", clock)
        for symbol in settings.symbols:
            await step(f"REST {symbol} {settings.timeframe} candles", lambda: candles(symbol))
        await step("REST account balance", balance)

        base, pair = settings.binance_ws_url, settings.symbols[0].lower()
        for symbol in settings.symbols:
            url = f"{base}/market/ws/{symbol.lower()}@kline_{settings.timeframe}"
            await step(f"WS {symbol} klines (/market)", lambda: read_stream(url))
        await step("WS book (/public)", lambda: read_stream(f"{base}/public/ws/{pair}@bookTicker"))
        await step("WS legacy path (info only)", lambda: read_stream(f"{base}/ws/{pair}@markPrice@1s"), warn_only=True)

        async def private_stream() -> str:
            if not settings.has_api_keys:
                raise RuntimeError("Needs API keys")
            key = await client.create_listen_key()
            url = assert_demo_ws_url(f"{base}/private/ws?listenKey={key}")
            async with websockets.connect(url, open_timeout=30, happy_eyeballs_delay=0.25) as socket:
                await asyncio.wait_for(await socket.ping(), 10)
            return "connected and answered ping (no account events tested)"

        await step("WS user stream (/private)", private_stream)

    failed = sum(1 for status, _, _ in results if status == "FAIL")
    lines = [
        "# Connection check report",
        "",
        f"Run at {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC. Failed checks: {failed}.",
        "",
        "| Result | Check | Detail |",
        "|---|---|---|",
    ]
    lines += [f"| {s} | {n} | {d.replace('|', '/').replace(chr(10), ' ')} |" for s, n, d in results]
    report = ROOT / "logs" / "connection_report.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"\n{'ALL CHECKS PASSED' if not failed else f'{failed} CHECK(S) FAILED'} - report: {report}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
