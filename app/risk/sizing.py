from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class PositionPlan:
    quantity: float
    notional: float
    stop_loss: float
    take_profit: float
    risk_amount: float
    margin_required: float


def round_down_step(value: float, step_size: float) -> float:
    if step_size <= 0:
        return value
    return math.floor(value / step_size) * step_size


def calculate_position_size(
    equity: float,
    entry_price: float,
    atr_value: float,
    side: str,
    risk_pct: float = 0.005,
    sl_atr_mult: float = 1.5,
    tp_atr_mult: float = 3.0,
    max_leverage: float = 3.0,
    fee_slippage_rate: float = 0.001,
    step_size: float = 0.001,
    min_qty: float = 0.001,
) -> PositionPlan | None:
    """
    Calculate position size using:
      quantity = (equity * risk_pct) / (stop_distance + fee_slippage_per_unit)
    Capped by max leverage and rounded down to exchange step size.
    """
    if equity <= 0 or entry_price <= 0 or atr_value <= 0:
        return None

    stop_distance = atr_value * sl_atr_mult
    tp_distance = atr_value * tp_atr_mult
    cost_per_unit = entry_price * fee_slippage_rate
    effective_risk_per_unit = stop_distance + cost_per_unit

    risk_amount = equity * risk_pct
    raw_qty = risk_amount / effective_risk_per_unit

    max_notional = equity * max_leverage
    max_qty_by_leverage = max_notional / entry_price
    capped_qty = min(raw_qty, max_qty_by_leverage)

    qty = round_down_step(capped_qty, step_size)
    if qty < min_qty:
        return None

    if side == "LONG":
        stop_loss = entry_price - stop_distance
        take_profit = entry_price + tp_distance
    elif side == "SHORT":
        stop_loss = entry_price + stop_distance
        take_profit = entry_price - tp_distance
    else:
        return None

    notional = qty * entry_price
    margin_required = notional / max_leverage

    return PositionPlan(
        quantity=round(qty, 8),
        notional=round(notional, 2),
        stop_loss=round(stop_loss, 4),
        take_profit=round(take_profit, 4),
        risk_amount=round(risk_amount, 2),
        margin_required=round(margin_required, 2),
    )
