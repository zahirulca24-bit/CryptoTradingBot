from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal, Optional

import pandas as pd

Action = Literal["LONG", "SHORT", "NONE"]


@dataclass(frozen=True)
class Signal:
    symbol: str
    action: Action
    price: float
    atr: float
    reason: str
    candle_time: str = ""
    ema_fast: float = 0.0
    ema_slow: float = 0.0
    rsi: float = 0.0


class BaseStrategy(ABC):
    name: str = "base"

    @abstractmethod
    def evaluate(self, symbol: str, candles: pd.DataFrame) -> Signal:
        """Analyze closed candles and return a trading Signal. Never places orders."""
        raise NotImplementedError
