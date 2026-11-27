"""
T4F x 369 — M15 Level Interaction Classifier

METHODOLOGY (from PDF):
  Observe how price reacts when it approaches a projected
  T4F x 369 numerical level.

  Valid Breakout:
    The M15 candle body closes decisively beyond the level.
    Further structural and liquidity assessment follows.
    A close beyond the level alone does NOT trigger a trade.

  Liquidity Sweep:
    Price wicks beyond a recognizable high or low near the level
    and closes back inside (BSL or SSL sweep).
    The sweep event triggers the M1 confirmation sequence.

ASSUMPTION — Breakout body threshold:
  The PDF does not prescribe a universal body-size percentage.
  `breakout_body_ratio` is a configurable implementation assumption
  (default 0.5 = body must be ≥ 50 % of total candle range).
  This must be validated against annotated charts.
  Do not claim this is an original T4F x 369 rule.

ASSUMPTION — Level proximity tolerance:
  `level_tolerance` defines how close price must come to a projected
  level for the interaction to be considered relevant.
  Default = same as the numerical step (level acts as a zone ± step/2).
  This is an implementation assumption. Must be validated.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal, Optional

from t4f369.strategy.models import Candle, NumericalLevel


InteractionType = Literal["breakout", "sweep", "approach", "none"]


@dataclass(frozen=True)
class LevelInteraction:
    """
    Records how a candle interacted with a numerical level.

    interaction_type : "breakout" | "sweep" | "approach" | "none"
    candle_index     : Index of the interacting candle.
    level            : The NumericalLevel being tested.
    breakout_side    : "above" or "below" for breakouts.
    """
    interaction_type: InteractionType
    candle_index: int
    level: NumericalLevel
    breakout_side: Optional[Literal["above", "below"]] = None


def classify_interaction(
    candle: Candle,
    candle_index: int,
    level: NumericalLevel,
    breakout_body_ratio: Decimal = Decimal("0.5"),
    level_tolerance: Optional[Decimal] = None,
) -> LevelInteraction:
    """
    Classify how a single candle interacted with a projected level.

    Priority:
      1. Sweep   – wick beyond the level, close back inside.
      2. Breakout – body closes decisively beyond the level.
      3. Approach – candle range touches level zone but no close beyond.
      4. None     – no interaction.

    Args:
        candle              : The closed M15 candle to classify.
        candle_index        : Its index in the M15 series.
        level               : The T4F x 369 projected level.
        breakout_body_ratio : Min body-to-range ratio for breakout.
                              ASSUMPTION: default 0.5. Configurable.
        level_tolerance     : Price zone around the level for "approach".
                              ASSUMPTION: default = step / 2.

    Returns LevelInteraction.
    """
    p = level.price
    tol = level_tolerance if level_tolerance is not None \
        else Decimal(level.step) / Decimal("2")

    zone_upper = p + tol
    zone_lower = p - tol

    total_range = candle.total_range
    body        = candle.body_size

    # --- Sweep detection (wick beyond, close inside) ---

    # Bullish approach: level is below, candle wicks down
    if candle.low < p and candle.close > p:
        return LevelInteraction("sweep", candle_index, level)

    # Bearish approach: level is above, candle wicks up
    if candle.high > p and candle.close < p:
        return LevelInteraction("sweep", candle_index, level)

    # --- Breakout detection ---
    body_ratio = (body / total_range) if total_range > 0 else Decimal("0")

    if candle.close > p and body_ratio >= breakout_body_ratio:
        return LevelInteraction(
            "breakout", candle_index, level, breakout_side="above"
        )

    if candle.close < p and body_ratio >= breakout_body_ratio:
        return LevelInteraction(
            "breakout", candle_index, level, breakout_side="below"
        )

    # --- Approach ---
    if candle.low <= zone_upper and candle.high >= zone_lower:
        return LevelInteraction("approach", candle_index, level)

    return LevelInteraction("none", candle_index, level)


def scan_level_interactions(
    candles: list[Candle],
    levels: list[NumericalLevel],
    breakout_body_ratio: Decimal = Decimal("0.5"),
) -> list[LevelInteraction]:
    """
    Scan all candles against all projected levels.
    Returns every non-trivial (non-"none") interaction.
    """
    results: list[LevelInteraction] = []

    for i, candle in enumerate(candles):
        for level in levels:
            interaction = classify_interaction(
                candle, i, level, breakout_body_ratio
            )
            if interaction.interaction_type != "none":
                results.append(interaction)

    return results
