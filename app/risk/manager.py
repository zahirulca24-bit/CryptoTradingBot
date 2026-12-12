from __future__ import annotations

from dataclasses import dataclass

from app.engine.strategies.base import Signal
from app.risk.killswitch import DailyKillSwitch
from app.risk.sizing import PositionPlan, calculate_position_size


@dataclass(frozen=True)
class RiskDecision:
    approved: bool
    reason: str
    plan: PositionPlan | None = None


class RiskManager:
    def __init__(
        self,
        risk_pct: float = 0.005,
        max_leverage: float = 3.0,
        max_open_positions: int = 1,
        max_daily_drawdown_pct: float = 0.03,
        sl_atr_mult: float = 1.5,
        tp_atr_mult: float = 3.0,
    ) -> None:
        self.risk_pct = risk_pct
        self.max_leverage = max_leverage
        self.max_open_positions = max_open_positions
        self.sl_atr_mult = sl_atr_mult
        self.tp_atr_mult = tp_atr_mult
        self.killswitch = DailyKillSwitch(max_daily_drawdown_pct=max_daily_drawdown_pct)

    def evaluate(
        self,
        signal: Signal,
        equity: float,
        open_positions: int,
        bot_enabled: bool = True,
        step_size: float = 0.001,
        min_qty: float = 0.001,
    ) -> RiskDecision:
        if signal.action == "NONE":
            return RiskDecision(approved=False, reason="No trade signal")

        if not bot_enabled:
            return RiskDecision(approved=False, reason="Bot is paused/OFF")

        ks_hit, ks_reason = self.killswitch.check(equity)
        if ks_hit:
            return RiskDecision(approved=False, reason=ks_reason)

        if open_positions >= self.max_open_positions:
            return RiskDecision(
                approved=False,
                reason=f"Max open positions reached ({open_positions}/{self.max_open_positions})",
            )

        plan = calculate_position_size(
            equity=equity,
            entry_price=signal.price,
            atr_value=signal.atr,
            side=signal.action,
            risk_pct=self.risk_pct,
            sl_atr_mult=self.sl_atr_mult,
            tp_atr_mult=self.tp_atr_mult,
            max_leverage=self.max_leverage,
            step_size=step_size,
            min_qty=min_qty,
        )
        if plan is None:
            return RiskDecision(
                approved=False,
                reason="Calculated quantity below exchange minimum or invalid inputs",
            )

        return RiskDecision(approved=True, reason="Approved by RiskManager", plan=plan)
