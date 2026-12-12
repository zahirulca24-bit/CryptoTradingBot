from __future__ import annotations

import pandas as pd

from app.engine.indicators import add_indicators
from app.engine.strategies.base import BaseStrategy, Signal


class EmaRsiAtrStrategy(BaseStrategy):
    name = "ema_rsi_atr"

    def __init__(
        self,
        ema_fast: int = 9,
        ema_slow: int = 21,
        rsi_period: int = 14,
        atr_period: int = 14,
        long_rsi_min: float = 50.0,
        long_rsi_max: float = 70.0,
        short_rsi_min: float = 30.0,
        short_rsi_max: float = 50.0,
    ) -> None:
        self.ema_fast = ema_fast
        self.ema_slow = ema_slow
        self.rsi_period = rsi_period
        self.atr_period = atr_period
        self.long_rsi_min = long_rsi_min
        self.long_rsi_max = long_rsi_max
        self.short_rsi_min = short_rsi_min
        self.short_rsi_max = short_rsi_max

    def evaluate(self, symbol: str, candles: pd.DataFrame) -> Signal:
        min_bars = max(self.ema_slow, self.rsi_period, self.atr_period) + 5
        if len(candles) < min_bars:
            return Signal(
                symbol=symbol,
                action="NONE",
                price=float(candles["close"].iloc[-1]) if not candles.empty else 0.0,
                atr=0.0,
                reason=f"Insufficient candles ({len(candles)} < {min_bars})",
            )

        df = add_indicators(
            candles,
            ema_fast=self.ema_fast,
            ema_slow=self.ema_slow,
            rsi_period=self.rsi_period,
            atr_period=self.atr_period,
        )

        prev = df.iloc[-2]
        curr = df.iloc[-1]

        price = float(curr["close"])
        atr_val = float(curr["atr"])
        rsi_val = float(curr["rsi"])
        ef_prev, es_prev = float(prev["ema_fast"]), float(prev["ema_slow"])
        ef_curr, es_curr = float(curr["ema_fast"]), float(curr["ema_slow"])
        candle_time = str(curr["timestamp"]) if "timestamp" in df.columns else ""

        bullish_cross = ef_prev <= es_prev and ef_curr > es_curr
        bearish_cross = ef_prev >= es_prev and ef_curr < es_curr

        if bullish_cross and self.long_rsi_min <= rsi_val <= self.long_rsi_max:
            return Signal(
                symbol=symbol,
                action="LONG",
                price=price,
                atr=atr_val,
                reason=f"EMA{self.ema_fast} crossed above EMA{self.ema_slow}, RSI={rsi_val:.1f}",
                candle_time=candle_time,
                ema_fast=ef_curr,
                ema_slow=es_curr,
                rsi=rsi_val,
            )

        if bearish_cross and self.short_rsi_min <= rsi_val <= self.short_rsi_max:
            return Signal(
                symbol=symbol,
                action="SHORT",
                price=price,
                atr=atr_val,
                reason=f"EMA{self.ema_fast} crossed below EMA{self.ema_slow}, RSI={rsi_val:.1f}",
                candle_time=candle_time,
                ema_fast=ef_curr,
                ema_slow=es_curr,
                rsi=rsi_val,
            )

        return Signal(
            symbol=symbol,
            action="NONE",
            price=price,
            atr=atr_val,
            reason=f"No crossover signal (EMA{self.ema_fast}={ef_curr:.2f}, EMA{self.ema_slow}={es_curr:.2f}, RSI={rsi_val:.1f})",
            candle_time=candle_time,
            ema_fast=ef_curr,
            ema_slow=es_curr,
            rsi=rsi_val,
        )
