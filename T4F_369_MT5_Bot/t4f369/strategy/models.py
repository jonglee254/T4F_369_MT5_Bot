"""
T4F x 369 — Shared Data Models

All dataclasses used across strategy modules live here.
Keeping models separate from logic avoids circular imports.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Literal, Optional


Direction = Literal["bullish", "bearish"]
SwingKind = Literal["high", "low"]
RefType = Literal["high", "low"]


# ---------------------------------------------------------
# CANDLE
# ---------------------------------------------------------

@dataclass(frozen=True)
class Candle:
    """
    Single OHLC candle.

    Validation enforces basic OHLC consistency.
    'time' is an ISO-8601 string from the MT5 adapter.
    'timeframe' is a string label e.g. "M15", "M1".
    """
    time: str
    timeframe: str
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal

    def __post_init__(self) -> None:
        if self.high < self.low:
            raise ValueError("Candle high cannot be below low.")
        if self.high < max(self.open, self.close):
            raise ValueError("Candle high is below body.")
        if self.low > min(self.open, self.close):
            raise ValueError("Candle low is above body.")

    @property
    def is_bullish(self) -> bool:
        return self.close >= self.open

    @property
    def body_size(self) -> Decimal:
        return abs(self.close - self.open)

    @property
    def total_range(self) -> Decimal:
        return self.high - self.low


# ---------------------------------------------------------
# NUMERICAL LEVEL
# ---------------------------------------------------------

@dataclass(frozen=True)
class NumericalLevel:
    """
    A single T4F x 369 projected price level.

    index            : projection count from the reference swing.
    price            : projected price (decimals preserved).
    step             : numerical step (12, 15 or 18).
    digital_root     : computed DR of the reference price.
    reference_price  : original protected swing price.
    reference_type   : "high" or "low".
    """
    index: int
    price: Decimal
    step: int
    digital_root: int
    reference_price: Decimal
    reference_type: RefType


# ---------------------------------------------------------
# SWING
# ---------------------------------------------------------

@dataclass(frozen=True)
class Swing:
    """
    A confirmed swing high or low.

    index   : candle index in the data series.
    price   : high or low price of the swing candle.
    kind    : "high" or "low".
    time    : ISO-8601 timestamp of the swing candle.
    """
    index: int
    price: Decimal
    kind: SwingKind
    time: str


# ---------------------------------------------------------
# FAIR VALUE GAP
# ---------------------------------------------------------

@dataclass(frozen=True)
class FVG:
    """
    Three-candle Fair Value Gap.

    direction         : "bullish" or "bearish".
    first_candle_index: index of candle C1 in the series.
    third_candle_index: index of candle C3 in the series.
    lower             : lower boundary of the gap.
    upper             : upper boundary of the gap.
    midpoint          : 50% level of the gap.
    formed_at         : timestamp of the third (closing) candle.
    timeframe         : "M1" or "M15".
    """
    direction: Direction
    first_candle_index: int
    third_candle_index: int
    lower: Decimal
    upper: Decimal
    midpoint: Decimal
    formed_at: str
    timeframe: str = "M1"


# ---------------------------------------------------------
# LIQUIDITY SWEEP
# ---------------------------------------------------------

@dataclass(frozen=True)
class LiquiditySweep:
    """
    A detected BSL or SSL liquidity sweep.

    direction      : "bullish" (SSL swept) or "bearish" (BSL swept).
    candle_index   : index of the sweeping candle.
    swept_level    : the recognizable high or low that was swept.
    wick_extreme   : the wick high (BSL) or wick low (SSL).
    close          : closing price of the sweeping candle.
    time           : timestamp of the sweeping candle.
    timeframe      : "M15" (default).
    """
    direction: Direction
    candle_index: int
    swept_level: Decimal
    wick_extreme: Decimal
    close: Decimal
    time: str
    timeframe: str = "M15"


# ---------------------------------------------------------
# SETUP STATUS ENUM
# ---------------------------------------------------------

class SetupStatus(str, Enum):
    WAITING_FOR_DATA          = "WAITING_FOR_DATA"
    IDENTIFY_SWING            = "IDENTIFY_SWING"
    CALCULATE_LEVELS          = "CALCULATE_LEVELS"
    WAIT_M15_INTERACTION      = "WAIT_M15_INTERACTION"
    VALID_BREAKOUT            = "VALID_BREAKOUT"
    LIQUIDITY_SWEEP           = "LIQUIDITY_SWEEP"
    WAIT_M1_CONFIRMATION      = "WAIT_M1_CONFIRMATION"
    CONFIRMED_M1_REVERSAL     = "CONFIRMED_M1_REVERSAL"
    FIND_FVG                  = "FIND_FVG"
    WAIT_MIDPOINT             = "WAIT_MIDPOINT"
    CHECK_INVALIDATION        = "CHECK_INVALIDATION"
    CONFIRMED_SIGNAL          = "CONFIRMED_SIGNAL"
    INVALIDATED               = "INVALIDATED"
    EXPIRED                   = "EXPIRED"


# ---------------------------------------------------------
# SIGNAL RECORD
# ---------------------------------------------------------

@dataclass
class SignalRecord:
    """
    Complete auditable record for one T4F x 369 setup.

    Every field that influenced a decision is stored so the
    signal is explainable, reproducible and auditable.
    """
    setup_id: str
    instrument: str

    # Structural reference
    reference_swing: Optional[Swing] = None
    digital_root: Optional[int] = None
    numerical_step: Optional[int] = None
    numerical_level: Optional[NumericalLevel] = None

    # M15 interaction
    m15_interaction_type: Optional[str] = None      # "breakout" | "sweep"
    liquidity_level: Optional[Decimal] = None
    sweep: Optional[LiquiditySweep] = None

    # M1 confirmation
    m1_reversal_direction: Optional[Direction] = None
    m1_reversal_time: Optional[str] = None
    m1_reversal_bos_index: Optional[int] = None

    # FVG and midpoint
    fvg: Optional[FVG] = None
    midpoint_touched: bool = False
    midpoint_touch_time: Optional[str] = None

    # Entry and risk
    proposed_entry: Optional[Decimal] = None
    proposed_stop_loss: Optional[Decimal] = None
    invalidation_price: Optional[Decimal] = None

    # State
    status: SetupStatus = SetupStatus.WAITING_FOR_DATA
    invalidation_reason: Optional[str] = None
    signal_timestamp: Optional[str] = None

    # Assumptions applied (must be recorded)
    assumptions_applied: list[str] = field(default_factory=list)
