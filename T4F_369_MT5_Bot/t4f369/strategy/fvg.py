"""
T4F x 369 — Fair Value Gap (FVG) Detection

METHODOLOGY (from PDF):
  Standard three-candle FVG geometry.

  Bullish FVG  :  Low(C3) > High(C1)
    lower = High(C1)
    upper = Low(C3)

  Bearish FVG  :  High(C3) < Low(C1)
    lower = High(C3)
    upper = Low(C1)

  Midpoint = (lower + upper) / 2

  The PDF requires the FIRST FVG aligned with the confirmed M1
  reversal.  This module detects all FVGs; the signal engine
  selects the first eligible one using first_aligned_fvg().

  FVG detection and selection must use M1 indices only.
  Never compare M1 indices with M15 indices.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Literal, Optional

from t4f369.strategy.models import Candle, Direction, FVG


# ---------------------------------------------------------
# DETECT ALL FVGs IN A CANDLE SERIES
# ---------------------------------------------------------

def detect_fvgs(
    candles: list[Candle],
    timeframe: str = "M1",
) -> list[FVG]:
    """
    Scan a candle series for all bullish and bearish FVGs.

    Args:
        candles   : Closed candles (must NOT include the live candle).
        timeframe : Label stored on each FVG for index-safety.

    Returns all FVGs in chronological order.
    """
    results: list[FVG] = []

    for i in range(2, len(candles)):
        c1 = candles[i - 2]
        c3 = candles[i]

        # Bullish FVG: gap above C1 high, below C3 low
        if c3.low > c1.high:
            lower = c1.high
            upper = c3.low
            results.append(
                FVG(
                    direction="bullish",
                    first_candle_index=i - 2,
                    third_candle_index=i,
                    lower=lower,
                    upper=upper,
                    midpoint=(lower + upper) / Decimal("2"),
                    formed_at=c3.time,
                    timeframe=timeframe,
                )
            )

        # Bearish FVG: gap below C1 low, above C3 high
        if c3.high < c1.low:
            lower = c3.high
            upper = c1.low
            results.append(
                FVG(
                    direction="bearish",
                    first_candle_index=i - 2,
                    third_candle_index=i,
                    lower=lower,
                    upper=upper,
                    midpoint=(lower + upper) / Decimal("2"),
                    formed_at=c3.time,
                    timeframe=timeframe,
                )
            )

    return results


# ---------------------------------------------------------
# FIRST ALIGNED FVG AFTER REVERSAL
# ---------------------------------------------------------

def first_aligned_fvg(
    fvgs: list[FVG],
    reversal_index: int,
    direction: Direction,
) -> Optional[FVG]:
    """
    Return the first FVG matching `direction` whose third candle
    closed AFTER `reversal_index` in the same candle series.

    IMPORTANT:
      `reversal_index` and FVG candle indices must all belong to
      the same M1 dataset.  The caller must never mix M15 and M1
      indices.

    Returns None if no eligible FVG exists.
    """
    eligible = [
        fvg for fvg in fvgs
        if fvg.direction == direction
        and fvg.third_candle_index > reversal_index
    ]

    if not eligible:
        return None

    return min(eligible, key=lambda f: f.third_candle_index)


# ---------------------------------------------------------
# MIDPOINT RETEST DETECTION
# ---------------------------------------------------------

def has_midpoint_retest(candle: Candle, fvg: FVG) -> bool:
    """
    Return True if the candle's range (low to high) touches or
    contains the FVG midpoint.

    This is a geometric touch detector only.
    The signal engine must verify the full sequence before treating
    a midpoint touch as a valid entry opportunity.
    """
    return candle.low <= fvg.midpoint <= candle.high


def is_fvg_violated(candle: Candle, fvg: FVG) -> bool:
    """
    Return True if the candle has traded through (invalidated) the FVG.

    Bullish FVG violated : candle closes below fvg.lower.
    Bearish FVG violated : candle closes above fvg.upper.
    """
    if fvg.direction == "bullish":
        return candle.close < fvg.lower

    return candle.close > fvg.upper
