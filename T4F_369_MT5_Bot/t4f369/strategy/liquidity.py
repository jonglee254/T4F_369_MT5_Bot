"""
T4F x 369 — Liquidity Sweep Detection

METHODOLOGY (from PDF):
  BSL (Buy-Side Liquidity):
    Liquidity resting above recognizable highs.
    A sweep occurs when price wicks above a recognizable high
    and the candle CLOSES back below it.

  SSL (Sell-Side Liquidity):
    Liquidity resting below recognizable lows.
    A sweep occurs when price wicks below a recognizable low
    and the candle CLOSES back above it.

  A sweep alone does NOT trigger a trade.
  The sweep is stage 4 of the 8-stage workflow.
  M1 reversal confirmation must follow.

ASSUMPTION — Equal-high / equal-low clustering:
  The PDF acknowledges "recognizable equal highs/lows" as valid
  liquidity pools, but does not define a clustering tolerance.
  The optional `tolerance` parameter below is an implementation
  assumption.  Default = 0 (exact match).  Must be validated.

ASSUMPTION — Sweep validity window:
  The PDF does not specify how long a detected sweep remains
  valid.  The calling code (signal engine) is responsible for
  expiry management.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Optional

from t4f369.strategy.models import Candle, LiquiditySweep, Swing


# ---------------------------------------------------------
# BSL SWEEP
# ---------------------------------------------------------

def detect_bsl_sweep(
    candle: Candle,
    recognizable_high: Decimal,
    candle_index: int,
    tolerance: Decimal = Decimal("0"),
) -> Optional[LiquiditySweep]:
    """
    Bearish BSL sweep:
      candle.high > recognizable_high + tolerance
      AND
      candle.close < recognizable_high

    Args:
        candle            : The candidate sweeping candle.
        recognizable_high : The liquidity level being tested.
        candle_index      : Index in the data series.
        tolerance         : Optional pip-tolerance above the high.
                            ASSUMPTION: default = 0 (no tolerance).

    Returns LiquiditySweep or None.
    """
    if (
        candle.high > recognizable_high + tolerance
        and candle.close < recognizable_high
    ):
        return LiquiditySweep(
            direction="bearish",
            candle_index=candle_index,
            swept_level=recognizable_high,
            wick_extreme=candle.high,
            close=candle.close,
            time=candle.time,
            timeframe=candle.timeframe,
        )

    return None


# ---------------------------------------------------------
# SSL SWEEP
# ---------------------------------------------------------

def detect_ssl_sweep(
    candle: Candle,
    recognizable_low: Decimal,
    candle_index: int,
    tolerance: Decimal = Decimal("0"),
) -> Optional[LiquiditySweep]:
    """
    Bullish SSL sweep:
      candle.low < recognizable_low - tolerance
      AND
      candle.close > recognizable_low

    Args:
        candle           : The candidate sweeping candle.
        recognizable_low : The liquidity level being tested.
        candle_index     : Index in the data series.
        tolerance        : Optional pip-tolerance below the low.
                           ASSUMPTION: default = 0 (no tolerance).

    Returns LiquiditySweep or None.
    """
    if (
        candle.low < recognizable_low - tolerance
        and candle.close > recognizable_low
    ):
        return LiquiditySweep(
            direction="bullish",
            candle_index=candle_index,
            swept_level=recognizable_low,
            wick_extreme=candle.low,
            close=candle.close,
            time=candle.time,
            timeframe=candle.timeframe,
        )

    return None


# ---------------------------------------------------------
# SCAN ALL SWINGS FOR SWEEPS
# ---------------------------------------------------------

def scan_swings_for_sweeps(
    candles: list[Candle],
    swings: list[Swing],
    tolerance: Decimal = Decimal("0"),
) -> list[LiquiditySweep]:
    """
    Scan every candle against every confirmed swing to identify
    BSL and SSL sweeps.

    Returns list of all detected sweeps in chronological order.
    """
    highs = [s for s in swings if s.kind == "high"]
    lows  = [s for s in swings if s.kind == "low"]

    sweeps: list[LiquiditySweep] = []

    for i, candle in enumerate(candles):
        for high_swing in highs:
            if high_swing.index >= i:
                continue  # only test established highs
            result = detect_bsl_sweep(
                candle, high_swing.price, i, tolerance
            )
            if result:
                sweeps.append(result)

        for low_swing in lows:
            if low_swing.index >= i:
                continue
            result = detect_ssl_sweep(
                candle, low_swing.price, i, tolerance
            )
            if result:
                sweeps.append(result)

    return sweeps
