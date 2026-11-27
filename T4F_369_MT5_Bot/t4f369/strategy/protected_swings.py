"""
T4F x 369 — Protected Swing Identification

METHODOLOGY (from PDF):
  Structure first. Numbers second.

  A protected swing low is a meaningful swing low from which price
  rallies and produces a confirmed bullish BOS (close above a
  subsequent swing high), without having previously closed below
  that candidate low.

  A protected swing high is the mirror: a meaningful swing high
  from which price declines and produces a confirmed bearish BOS
  (close below a subsequent swing low), without having previously
  closed above that candidate high.

ASSUMPTION — Candidate swing detection:
  The PDF does not prescribe a fixed left/right candle count.
  The configurable fractal-style window (default left=2, right=2)
  is an implementation assumption.  It must be validated against
  annotated charts and can be changed in config/settings.py.

ASSUMPTION — BOS via candle close:
  Structural breaks are confirmed by a full candle close beyond the
  relevant swing price.  Wick penetrations alone do not confirm BOS.
  This is consistent with standard SMC practice but should be
  validated against the original PDF examples.
"""

from __future__ import annotations

from typing import Optional

from t4f369.strategy.models import Candle, Swing


# ---------------------------------------------------------
# 1. CANDIDATE SWING DETECTION
# ---------------------------------------------------------

def find_candidate_swings(
    candles: list[Candle],
    left_bars: int = 2,
    right_bars: int = 2,
) -> list[Swing]:
    """
    Identify local swing high and low candidates.

    A swing high at index i requires:
      candle[i].high > candle[j].high  for all j in
      [i-left_bars … i-1] and [i+1 … i+right_bars]

    A swing low at index i requires:
      candle[i].low < candle[j].low  for all j in
      [i-left_bars … i-1] and [i+1 … i+right_bars]

    The final right_bars candles are excluded so we never
    confirm a swing using candles that have not yet closed.

    ASSUMPTION: left_bars and right_bars default to 2.
    These are configurable.  The PDF does not fix these values.
    """
    if left_bars < 1 or right_bars < 1:
        raise ValueError(
            "left_bars and right_bars must each be at least 1."
        )

    swings: list[Swing] = []

    for i in range(left_bars, len(candles) - right_bars):
        c = candles[i]
        window = candles[i - left_bars:i] + candles[i + 1:i + right_bars + 1]

        if all(c.high > w.high for w in window):
            swings.append(Swing(i, c.high, "high", c.time))

        if all(c.low < w.low for w in window):
            swings.append(Swing(i, c.low, "low", c.time))

    # Return in chronological order
    return sorted(swings, key=lambda s: s.index)


# ---------------------------------------------------------
# 2. BREAK OF STRUCTURE
# ---------------------------------------------------------

def find_bullish_bos(
    candles: list[Candle],
    swing_high: Swing,
    start_index: Optional[int] = None,
) -> Optional[int]:
    """
    Bullish BOS: first candle that CLOSES above swing_high.price
    at or after start_index (default: swing_high.index + 1).
    Returns the candle index or None.
    """
    start = swing_high.index + 1 if start_index is None else start_index

    for i in range(start, len(candles)):
        if candles[i].close > swing_high.price:
            return i

    return None


def find_bearish_bos(
    candles: list[Candle],
    swing_low: Swing,
    start_index: Optional[int] = None,
) -> Optional[int]:
    """
    Bearish BOS: first candle that CLOSES below swing_low.price
    at or after start_index (default: swing_low.index + 1).
    Returns the candle index or None.
    """
    start = swing_low.index + 1 if start_index is None else start_index

    for i in range(start, len(candles)):
        if candles[i].close < swing_low.price:
            return i

    return None


# ---------------------------------------------------------
# 3. PROTECTED SWING IDENTIFICATION
# ---------------------------------------------------------

def find_protected_swing_low(
    candles: list[Candle],
    swings: list[Swing],
) -> Optional[Swing]:
    """
    Identify the most recent protected swing low.

    Algorithm:
      For each swing low (most recent first):
        For each subsequent swing high:
          Check for a bullish BOS after that swing high.
          If found, verify no candle closed below the swing low
          between the low and the BOS candle.
          If the low survives this check, it is protected.

    Returns the most recently formed protected low, or None.
    """
    lows  = [s for s in swings if s.kind == "low"]
    highs = [s for s in swings if s.kind == "high"]

    for low in reversed(lows):
        later_highs = [h for h in highs if h.index > low.index]

        for high in later_highs:
            bos_idx = find_bullish_bos(candles, high, high.index + 1)

            if bos_idx is None:
                continue

            # Check invalidation: did price close below the low?
            invalidated = any(
                candles[j].close < low.price
                for j in range(low.index + 1, bos_idx + 1)
            )

            if not invalidated:
                return low

    return None


def find_protected_swing_high(
    candles: list[Candle],
    swings: list[Swing],
) -> Optional[Swing]:
    """
    Identify the most recent protected swing high.

    Algorithm:
      For each swing high (most recent first):
        For each subsequent swing low:
          Check for a bearish BOS after that swing low.
          If found, verify no candle closed above the swing high
          between the high and the BOS candle.
          If the high survives this check, it is protected.

    Returns the most recently formed protected high, or None.
    """
    highs = [s for s in swings if s.kind == "high"]
    lows  = [s for s in swings if s.kind == "low"]

    for high in reversed(highs):
        later_lows = [l for l in lows if l.index > high.index]

        for low in later_lows:
            bos_idx = find_bearish_bos(candles, low, low.index + 1)

            if bos_idx is None:
                continue

            invalidated = any(
                candles[j].close > high.price
                for j in range(high.index + 1, bos_idx + 1)
            )

            if not invalidated:
                return high

    return None
