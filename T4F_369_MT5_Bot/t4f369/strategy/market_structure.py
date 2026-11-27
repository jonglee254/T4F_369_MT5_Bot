"""
T4F x 369 — M1 Market Structure Reversal Engine

METHODOLOGY (from PDF):
  After a liquidity sweep on M15, the bot moves to M1 and waits
  for a confirmed market-structure reversal in the required direction.

  Bearish reversal (after BSL sweep):
    Price must form a confirmed swing high, then a swing low, and
    then CLOSE below that swing low — confirming bearish BOS on M1.

  Bullish reversal (after SSL sweep):
    Price must form a confirmed swing low, then a swing high, and
    then CLOSE above that swing high — confirming bullish BOS on M1.

  "Confirmed" means right-side candles have closed.
  A single candle closing in one direction is NOT a reversal.

ASSUMPTION — M1 pivot windows:
  The PDF does not specify M1 left/right bar counts.
  Default left=1, right=1 on M1 is an implementation assumption
  designed to capture micro-structure quickly.
  Must be validated against annotated chart examples.
  Configurable in config/settings.py.

ASSUMPTION — Reversal confirmation mechanism:
  The implemented model: detect a fresh swing in the reversal
  direction, then confirm BOS through the most recent opposing
  swing.  This is a standard ICT/SMC interpretation adapted for M1.
  The PDF describes the concept; the exact pivot selection must be
  validated against source charts.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from t4f369.strategy.models import Candle, Direction, Swing
from t4f369.strategy.protected_swings import (
    find_candidate_swings,
    find_bullish_bos,
    find_bearish_bos,
)


@dataclass(frozen=True)
class ReversalResult:
    """
    Result of an M1 reversal check.

    confirmed         : True if reversal is confirmed.
    direction         : Direction of the reversal.
    bos_candle_index  : Index of the BOS confirmation candle.
    bos_candle_time   : Timestamp of the BOS candle.
    structure_pivot   : The swing that was broken to confirm BOS.
    """
    confirmed: bool
    direction: Direction
    bos_candle_index: Optional[int] = None
    bos_candle_time: Optional[str] = None
    structure_pivot: Optional[Swing] = None


def check_m1_bearish_reversal(
    m1_candles: list[Candle],
    sweep_candle_index: int,
    left_bars: int = 1,
    right_bars: int = 1,
) -> ReversalResult:
    """
    Check for a confirmed bearish M1 reversal after a BSL sweep.

    Process:
      1. Scan M1 candles from sweep_candle_index onward.
      2. Find candidate swing highs in that window.
      3. Find candidate swing lows below those highs.
      4. Confirm bearish BOS: a close below the first relevant low.

    Args:
        m1_candles         : Full M1 closed-candle dataset.
        sweep_candle_index : M1 index at or after the BSL sweep.
        left_bars          : M1 swing detection left window.
        right_bars         : M1 swing detection right window.

    Returns ReversalResult.
    """
    # Only look at candles from the sweep onward
    window = m1_candles[sweep_candle_index:]

    if len(window) < left_bars + right_bars + 2:
        return ReversalResult(confirmed=False, direction="bearish")

    swings = find_candidate_swings(window, left_bars, right_bars)

    # Remap swing indices to global m1_candles indices
    offset = sweep_candle_index
    global_swings = [
        Swing(s.index + offset, s.price, s.kind, s.time)
        for s in swings
    ]

    highs = [s for s in global_swings if s.kind == "high"]
    lows  = [s for s in global_swings if s.kind == "low"]

    if not highs or not lows:
        return ReversalResult(confirmed=False, direction="bearish")

    # First swing high after sweep
    pivot_high = min(highs, key=lambda s: s.index)

    # Swing lows that formed after the pivot high
    later_lows = [l for l in lows if l.index > pivot_high.index]

    if not later_lows:
        return ReversalResult(confirmed=False, direction="bearish")

    # First such low becomes the BOS reference
    pivot_low = min(later_lows, key=lambda s: s.index)

    bos_idx = find_bearish_bos(m1_candles, pivot_low, pivot_low.index + 1)

    if bos_idx is None:
        return ReversalResult(confirmed=False, direction="bearish")

    return ReversalResult(
        confirmed=True,
        direction="bearish",
        bos_candle_index=bos_idx,
        bos_candle_time=m1_candles[bos_idx].time,
        structure_pivot=pivot_low,
    )


def check_m1_bullish_reversal(
    m1_candles: list[Candle],
    sweep_candle_index: int,
    left_bars: int = 1,
    right_bars: int = 1,
) -> ReversalResult:
    """
    Check for a confirmed bullish M1 reversal after an SSL sweep.

    Process:
      1. Scan M1 candles from sweep_candle_index onward.
      2. Find candidate swing lows in that window.
      3. Find candidate swing highs above those lows.
      4. Confirm bullish BOS: a close above the first relevant high.

    Returns ReversalResult.
    """
    window = m1_candles[sweep_candle_index:]

    if len(window) < left_bars + right_bars + 2:
        return ReversalResult(confirmed=False, direction="bullish")

    swings = find_candidate_swings(window, left_bars, right_bars)

    offset = sweep_candle_index
    global_swings = [
        Swing(s.index + offset, s.price, s.kind, s.time)
        for s in swings
    ]

    highs = [s for s in global_swings if s.kind == "high"]
    lows  = [s for s in global_swings if s.kind == "low"]

    if not highs or not lows:
        return ReversalResult(confirmed=False, direction="bullish")

    # First swing low after sweep
    pivot_low = min(lows, key=lambda s: s.index)

    # Swing highs that formed after the pivot low
    later_highs = [h for h in highs if h.index > pivot_low.index]

    if not later_highs:
        return ReversalResult(confirmed=False, direction="bullish")

    pivot_high = min(later_highs, key=lambda s: s.index)

    bos_idx = find_bullish_bos(m1_candles, pivot_high, pivot_high.index + 1)

    if bos_idx is None:
        return ReversalResult(confirmed=False, direction="bullish")

    return ReversalResult(
        confirmed=True,
        direction="bullish",
        bos_candle_index=bos_idx,
        bos_candle_time=m1_candles[bos_idx].time,
        structure_pivot=pivot_high,
    )
