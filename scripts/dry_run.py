from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.engine.strategies.ema_rsi_atr import EmaRsiAtrStrategy
from app.exchange.client import BinanceDemoClient
from app.risk.manager import RiskManager

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XAUUSDT"]
TIMEFRAME = "15m"


async def main() -> None:
    client = BinanceDemoClient()
    strategy = EmaRsiAtrStrategy()
    risk = RiskManager()

    try:
        balance = await client.fetch_balance()
        equity = float(balance.get("USDT", {}).get("total", 0.0))
        print(f"=== PHASE 3 DRY RUN (NO ORDERS PLACED) | Equity: {equity:.2f} USDT ===\n")

        for sym in SYMBOLS:
            ohlcv = await client.fetch_ohlcv(sym, timeframe=TIMEFRAME, limit=100)
            if len(ohlcv) < 3:
                print(f"[{sym}] Not enough candles.")
                continue

            # Exclude the currently forming candle
            closed = ohlcv[:-1]
            df = pd.DataFrame(
                closed,
                columns=["timestamp", "open", "high", "low", "close", "volume"],
            )
            df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)

            signal = strategy.evaluate(sym, df)
            decision = risk.evaluate(signal, equity=equity, open_positions=0, bot_enabled=True)

            print(f"[{sym}] Close={signal.price:.4f} | RSI={signal.rsi:.1f} | ATR={signal.atr:.4f}")
            print(f"   Signal  : {signal.action} ({signal.reason})")
            print(f"   Risk    : {'APPROVED' if decision.approved else 'REJECTED'} ({decision.reason})")
            if decision.plan:
                print(
                    f"   Plan    : qty={decision.plan.quantity} | SL={decision.plan.stop_loss} "
                    f"| TP={decision.plan.take_profit} | risk={decision.plan.risk_amount} USDT"
                )
            print()
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
