from datetime import datetime, timezone

import numpy as np
import pandas as pd

from app.engine.indicators import add_indicators
from app.engine.strategies.base import Signal
from app.engine.strategies.ema_rsi_atr import EmaRsiAtrStrategy
from app.risk.killswitch import DailyKillSwitch
from app.risk.manager import RiskManager
from app.risk.sizing import calculate_position_size


def _make_df(closes: list[float]) -> pd.DataFrame:
    arr = np.array(closes, dtype=float)
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2026-12-01", periods=len(arr), freq="15min", tz="UTC"),
            "open": arr,
            "high": arr + 5.0,
            "low": arr - 5.0,
            "close": arr,
            "volume": np.full(len(arr), 100.0),
        }
    )


def test_indicators_shape_and_bounds():
    df = _make_df([100 + i * 0.5 for i in range(60)])
    out = add_indicators(df)
    assert {"ema_fast", "ema_slow", "rsi", "atr"}.issubset(out.columns)
    assert out["rsi"].iloc[-1] >= 0 and out["rsi"].iloc[-1] <= 100
    assert out["atr"].iloc[-1] > 0


def test_position_sizing_math():
    plan = calculate_position_size(
        equity=4000.0,
        entry_price=50000.0,
        atr_value=500.0,
        side="LONG",
        risk_pct=0.005,
        sl_atr_mult=1.5,
        tp_atr_mult=3.0,
        max_leverage=3.0,
        step_size=0.001,
        min_qty=0.001,
    )
    assert plan is not None
    assert plan.quantity > 0
    assert plan.notional <= 4000.0 * 3.0
    assert plan.stop_loss < 50000.0
    assert plan.take_profit > 50000.0


def test_killswitch_triggers_and_resets_next_day():
    ks = DailyKillSwitch(max_daily_drawdown_pct=0.03)
    day1 = datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)
    day2 = datetime(2026, 12, 13, 0, 5, tzinfo=timezone.utc)

    hit, _ = ks.check(4000.0, now=day1)
    assert not hit

    hit, reason = ks.check(3870.0, now=day1)  # 3.25% drawdown
    assert hit
    assert "Daily drawdown limit hit" in reason

    hit_next_day, _ = ks.check(3870.0, now=day2)
    assert not hit_next_day


def test_risk_manager_blocks_when_max_positions_reached():
    rm = RiskManager(max_open_positions=1)
    sig = Signal(symbol="BTCUSDT", action="LONG", price=50000.0, atr=300.0, reason="test")
    dec = rm.evaluate(sig, equity=4200.0, open_positions=1, bot_enabled=True)
    assert not dec.approved
    assert "Max open positions" in dec.reason


def test_strategy_returns_none_on_insufficient_data():
    strat = EmaRsiAtrStrategy()
    sig = strat.evaluate("BTCUSDT", _make_df([100.0] * 5))
    assert sig.action == "NONE"
