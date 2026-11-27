"""
T4F x 369 — Numerical Mapping Engine
Source: Original 10-page T4F x 369 PDF.

Implements:
  - Digital-root calculation (integer portion only).
  - Original 369 numerical mapping table.
  - Level projection from protected swing highs and lows.
  - Decimal preservation (Decimal arithmetic throughout).

METHODOLOGY NOTE:
  Digital root uses only the integer portion of the reference price.
  The full reference price (including decimals) is preserved for
  all level projections.

ASSUMPTION NOTE:
  No assumptions are introduced in this module. All logic derives
  directly from the PDF's numerical methodology.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from t4f369.strategy.models import NumericalLevel


# ---------------------------------------------------------
# ORIGINAL MAPPING TABLE (do not modify)
# ---------------------------------------------------------
_ROOT_TO_STEP: dict[int, int] = {
    1: 12, 4: 12, 7: 12,
    2: 15, 5: 15, 8: 15,
    3: 18, 6: 18, 9: 18,
}


def digital_root(price: Decimal) -> int:
    """
    Calculate the digital root using only the integer portion
    of the reference price.

    Process:
      1. Extract the integer part.
      2. Sum its digits.
      3. Repeat until one digit remains.

    Examples:
      4023        -> 4+0+2+3 = 9           -> 9
      4217.395    -> 4+2+1+7 = 14 -> 1+4   -> 5
      4066.535    -> 4+0+6+6 = 16 -> 1+6   -> 7
    """
    integer_part = int(abs(price))

    if integer_part == 0:
        return 0

    while integer_part > 9:
        integer_part = sum(int(d) for d in str(integer_part))

    return integer_part


def numerical_step(price: Decimal) -> tuple[int, int]:
    """
    Return (digital_root, numerical_step) for a reference price.

    Mapping:
      DR 1, 4, 7 -> step 12
      DR 2, 5, 8 -> step 15
      DR 3, 6, 9 -> step 18
    """
    root = digital_root(price)

    if root not in _ROOT_TO_STEP:
        raise ValueError(
            f"Digital root {root} has no entry in the 369 mapping."
        )

    return root, _ROOT_TO_STEP[root]


def project_levels(
    reference_price: Decimal,
    reference_type: Literal["high", "low"],
    number_of_levels: int = 5,
) -> list[NumericalLevel]:
    """
    Project T4F x 369 price levels from a protected swing.

    Protected HIGH  -> subtract the same step repeatedly.
    Protected LOW   -> add the same step repeatedly.

    Decimal places from the reference price are preserved.

    Args:
        reference_price:   Exact price of the protected swing.
        reference_type:    "high" or "low".
        number_of_levels:  How many levels to project (default 5).

    Returns:
        List of NumericalLevel dataclasses in projection order.
    """
    if number_of_levels < 1:
        raise ValueError("number_of_levels must be at least 1.")

    root, step = numerical_step(reference_price)
    step_d = Decimal(step)

    levels: list[NumericalLevel] = []

    for n in range(1, number_of_levels + 1):
        if reference_type == "high":
            projected = reference_price - step_d * n
        elif reference_type == "low":
            projected = reference_price + step_d * n
        else:
            raise ValueError(
                "reference_type must be 'high' or 'low'."
            )

        levels.append(
            NumericalLevel(
                index=n,
                price=projected,
                step=step,
                digital_root=root,
                reference_price=reference_price,
                reference_type=reference_type,
            )
        )

    return levels
