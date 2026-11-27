"""
T4F x 369 — Position Sizing and Risk Engine

Risk management is completely separate from the strategy engine.
This module must never change the trade direction or entry rules.

Supported risk profiles (configurable in config/settings.py):
  Safe          0.25 % per trade
  Moderate      0.50 % per trade
  Vigorous      1.00 % per trade
  Very Vigorous 1.50 % per trade

RULES (non-negotiable):
  - Position size is derived from actual entry/stop distance.
  - No martingale.
  - No averaging down.
  - No automatic loss-recovery multipliers.
  - Leverage does not automatically increase position size.
  - Free margin is verified before any sizing result is returned.

ASSUMPTION — Compounding modes:
  EQUITY_COMPOUND  : risk% applied to current equity each trade.
  FIXED_INITIAL    : risk% applied to the equity at session start.
  Mode must be selectable in the dashboard; default is EQUITY_COMPOUND.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN
from enum import Enum
from typing import Optional

logger = logging.getLogger(__name__)


class RiskProfile(str, Enum):
    SAFE          = "safe"
    MODERATE      = "moderate"
    VIGOROUS      = "vigorous"
    VERY_VIGOROUS = "very_vigorous"


class CompoundMode(str, Enum):
    EQUITY_COMPOUND = "equity_compound"
    FIXED_INITIAL   = "fixed_initial"


RISK_PERCENT: dict[RiskProfile, Decimal] = {
    RiskProfile.SAFE:          Decimal("0.25"),
    RiskProfile.MODERATE:      Decimal("0.50"),
    RiskProfile.VIGOROUS:      Decimal("1.00"),
    RiskProfile.VERY_VIGOROUS: Decimal("1.50"),
}


@dataclass(frozen=True)
class PositionSizeResult:
    """
    Result of a position-size calculation.

    volume           : Calculated lot size (rounded to broker increment).
    risk_amount      : Monetary risk in account currency.
    stop_distance    : Price distance to stop (in price units).
    risk_percent     : Configured risk %.
    tick_risk        : Number of ticks to the stop.
    base_equity      : Equity used for the calculation.
    warnings         : Any sizing warnings (e.g. volume capped).
    valid            : False if sizing fails safety checks.
    """
    volume: Decimal
    risk_amount: Decimal
    stop_distance: Decimal
    risk_percent: Decimal
    tick_risk: Decimal
    base_equity: Decimal
    warnings: list[str]
    valid: bool


@dataclass
class RiskEngine:
    """
    Per-account risk calculator.

    Args:
        account_id       : Account identifier (string).
        profile          : Risk profile enum.
        compound_mode    : Equity or fixed-initial compounding.
        initial_equity   : Equity at session start (for FIXED_INITIAL).
        max_daily_loss_pct  : Maximum daily loss as % of equity.
        max_drawdown_pct    : Maximum account drawdown % before halt.
        max_positions       : Maximum simultaneous open positions.
        max_aggregate_risk  : Maximum combined risk % across positions.
        min_free_margin_pct : Minimum free-margin % before rejecting.
    """
    account_id: str
    profile: RiskProfile = RiskProfile.MODERATE
    compound_mode: CompoundMode = CompoundMode.EQUITY_COMPOUND
    initial_equity: Decimal = Decimal("0")
    max_daily_loss_pct: Decimal = Decimal("3.0")
    max_drawdown_pct: Decimal = Decimal("10.0")
    max_positions: int = 3
    max_aggregate_risk: Decimal = Decimal("3.0")
    min_free_margin_pct: Decimal = Decimal("20.0")

    _daily_loss: Decimal = Decimal("0")
    _open_positions_risk: list[Decimal] = None  # type: ignore

    def __post_init__(self) -> None:
        if self._open_positions_risk is None:
            self._open_positions_risk = []

    # ---------------------------------------------------------
    # SAFETY CHECKS
    # ---------------------------------------------------------

    def daily_loss_limit_reached(self, current_equity: Decimal) -> bool:
        base = self.initial_equity if self.initial_equity > 0 else current_equity
        limit = base * self.max_daily_loss_pct / Decimal("100")
        return self._daily_loss >= limit

    def max_positions_reached(self) -> bool:
        return len(self._open_positions_risk) >= self.max_positions

    def aggregate_risk_exceeded(self) -> bool:
        total = sum(self._open_positions_risk)
        return total >= self.max_aggregate_risk

    def margin_ok(
        self,
        free_margin: Decimal,
        equity: Decimal,
    ) -> bool:
        if equity <= 0:
            return False
        margin_pct = (free_margin / equity) * Decimal("100")
        return margin_pct >= self.min_free_margin_pct

    # ---------------------------------------------------------
    # POSITION SIZING
    # ---------------------------------------------------------

    def calculate_position_size(
        self,
        current_equity: Decimal,
        entry_price: Decimal,
        stop_loss_price: Decimal,
        tick_size: Decimal,
        tick_value: Decimal,
        contract_size: Decimal,
        min_volume: Decimal,
        max_volume: Decimal,
        volume_step: Decimal,
        free_margin: Decimal,
    ) -> PositionSizeResult:
        """
        Calculate lot size from entry/stop distance and account specs.

        Uses:
          risk_amount = base_equity * risk_percent / 100
          stop_distance = |entry - stop_loss|
          tick_risk = stop_distance / tick_size
          monetary_risk_per_lot = tick_risk * tick_value
          volume = risk_amount / monetary_risk_per_lot

        Volume is clipped to [min_volume, max_volume] and rounded
        down to the nearest volume_step.
        """
        warnings: list[str] = []

        # Choose compounding base
        if (
            self.compound_mode == CompoundMode.FIXED_INITIAL
            and self.initial_equity > 0
        ):
            base_equity = self.initial_equity
        else:
            base_equity = current_equity

        risk_pct = RISK_PERCENT[self.profile]
        risk_amount = base_equity * risk_pct / Decimal("100")

        stop_distance = abs(entry_price - stop_loss_price)
        if stop_distance == 0:
            logger.error("Stop distance is zero — cannot size position.")
            return PositionSizeResult(
                volume=Decimal("0"), risk_amount=risk_amount,
                stop_distance=stop_distance, risk_percent=risk_pct,
                tick_risk=Decimal("0"), base_equity=base_equity,
                warnings=["Stop distance is zero."], valid=False,
            )

        tick_risk = stop_distance / tick_size
        monetary_risk_per_lot = tick_risk * tick_value

        if monetary_risk_per_lot <= 0:
            return PositionSizeResult(
                volume=Decimal("0"), risk_amount=risk_amount,
                stop_distance=stop_distance, risk_percent=risk_pct,
                tick_risk=tick_risk, base_equity=base_equity,
                warnings=["Monetary risk per lot is zero or negative."],
                valid=False,
            )

        raw_volume = risk_amount / monetary_risk_per_lot

        # Snap to volume step
        steps = int(raw_volume / volume_step)
        volume = volume_step * steps

        # Clip to broker limits
        if volume < min_volume:
            warnings.append(
                f"Calculated volume {volume} < min {min_volume}. "
                f"Using minimum."
            )
            volume = min_volume

        if volume > max_volume:
            warnings.append(
                f"Calculated volume {volume} > max {max_volume}. "
                f"Capped at maximum."
            )
            volume = max_volume

        # Margin check
        if not self.margin_ok(free_margin, current_equity):
            warnings.append("Free margin below minimum threshold.")
            return PositionSizeResult(
                volume=Decimal("0"), risk_amount=risk_amount,
                stop_distance=stop_distance, risk_percent=risk_pct,
                tick_risk=tick_risk, base_equity=base_equity,
                warnings=warnings, valid=False,
            )

        # Daily / position limit checks
        if self.daily_loss_limit_reached(current_equity):
            warnings.append("Daily loss limit reached. No new positions.")
            return PositionSizeResult(
                volume=Decimal("0"), risk_amount=risk_amount,
                stop_distance=stop_distance, risk_percent=risk_pct,
                tick_risk=tick_risk, base_equity=base_equity,
                warnings=warnings, valid=False,
            )

        if self.max_positions_reached():
            warnings.append(
                f"Maximum open positions ({self.max_positions}) reached."
            )
            return PositionSizeResult(
                volume=Decimal("0"), risk_amount=risk_amount,
                stop_distance=stop_distance, risk_percent=risk_pct,
                tick_risk=tick_risk, base_equity=base_equity,
                warnings=warnings, valid=False,
            )

        if self.aggregate_risk_exceeded():
            warnings.append("Aggregate risk limit exceeded.")
            return PositionSizeResult(
                volume=Decimal("0"), risk_amount=risk_amount,
                stop_distance=stop_distance, risk_percent=risk_pct,
                tick_risk=tick_risk, base_equity=base_equity,
                warnings=warnings, valid=False,
            )

        return PositionSizeResult(
            volume=volume,
            risk_amount=risk_amount,
            stop_distance=stop_distance,
            risk_percent=risk_pct,
            tick_risk=tick_risk,
            base_equity=base_equity,
            warnings=warnings,
            valid=True,
        )

    # ---------------------------------------------------------
    # STATE UPDATES
    # ---------------------------------------------------------

    def record_loss(self, amount: Decimal) -> None:
        self._daily_loss += amount

    def record_open_position(self, risk_pct: Decimal) -> None:
        self._open_positions_risk.append(risk_pct)

    def record_closed_position(
        self, risk_pct: Decimal, pnl: Decimal
    ) -> None:
        if risk_pct in self._open_positions_risk:
            self._open_positions_risk.remove(risk_pct)
        if pnl < 0:
            self.record_loss(abs(pnl))

    def reset_daily(self) -> None:
        self._daily_loss = Decimal("0")
