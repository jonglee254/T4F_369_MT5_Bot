"""
Unit tests — T4F x 369 Numerical Calculations

Covers:
  - digital_root() against all PDF examples.
  - numerical_step() mapping table.
  - project_levels() arithmetic, direction and decimal preservation.
"""

import pytest
from decimal import Decimal

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

from t4f369.strategy.numerical_369 import (
    digital_root,
    numerical_step,
    project_levels,
)


# ---------------------------------------------------------
# digital_root
# ---------------------------------------------------------

class TestDigitalRoot:

    def test_pdf_example_4023(self):
        # 4+0+2+3 = 9
        assert digital_root(Decimal("4023")) == 9

    def test_pdf_example_4217_395(self):
        # integer 4217 -> 4+2+1+7=14 -> 1+4=5
        assert digital_root(Decimal("4217.395")) == 5

    def test_pdf_example_4066_535(self):
        # integer 4066 -> 4+0+6+6=16 -> 1+6=7
        assert digital_root(Decimal("4066.535")) == 7

    def test_single_digit(self):
        assert digital_root(Decimal("7")) == 7
        assert digital_root(Decimal("1")) == 1
        assert digital_root(Decimal("9")) == 9

    def test_zero(self):
        assert digital_root(Decimal("0")) == 0
        assert digital_root(Decimal("0.999")) == 0

    def test_negative_uses_abs(self):
        # negative price should still work (abs of integer part)
        assert digital_root(Decimal("-4023")) == 9


# ---------------------------------------------------------
# numerical_step
# ---------------------------------------------------------

class TestNumericalStep:

    @pytest.mark.parametrize("price,expected_root,expected_step", [
        ("4023",    9, 18),   # PDF example
        ("4217.395", 5, 15),  # PDF example
        ("4066.535", 7, 12),  # PDF example
        ("111",     3, 18),   # 1+1+1=3
        ("200",     2, 15),   # 2+0+0=2
        ("19",      1, 12),   # 1+9=10 -> 1+0=1
        ("100",     1, 12),   # 1+0+0=1
    ])
    def test_mapping(self, price, expected_root, expected_step):
        root, step = numerical_step(Decimal(price))
        assert root == expected_root
        assert step == expected_step


# ---------------------------------------------------------
# project_levels
# ---------------------------------------------------------

class TestProjectLevels:

    def test_high_pdf_example(self):
        """PDF example: high 4023, DR=9, step=18"""
        levels = project_levels(Decimal("4023"), "high", 4)
        prices = [l.price for l in levels]
        assert prices[0] == Decimal("4005")
        assert prices[1] == Decimal("3987")
        assert prices[2] == Decimal("3969")
        assert prices[3] == Decimal("3951")

    def test_low_pdf_example(self):
        """PDF example: low 4066.535, DR=7, step=12"""
        levels = project_levels(Decimal("4066.535"), "low", 4)
        prices = [l.price for l in levels]
        assert prices[0] == Decimal("4078.535")
        assert prices[1] == Decimal("4090.535")
        assert prices[2] == Decimal("4102.535")
        assert prices[3] == Decimal("4114.535")

    def test_decimal_preservation(self):
        """PDF example: 4217.395 — decimals must be preserved."""
        levels = project_levels(Decimal("4217.395"), "high", 3)
        assert levels[0].price == Decimal("4202.395")
        assert levels[1].price == Decimal("4187.395")
        assert levels[2].price == Decimal("4172.395")

    def test_level_metadata(self):
        levels = project_levels(Decimal("4023"), "high", 2)
        assert levels[0].index == 1
        assert levels[1].index == 2
        assert levels[0].digital_root == 9
        assert levels[0].step == 18
        assert levels[0].reference_price == Decimal("4023")
        assert levels[0].reference_type == "high"

    def test_invalid_reference_type(self):
        with pytest.raises(ValueError):
            project_levels(Decimal("4023"), "middle")  # type: ignore

    def test_zero_levels_raises(self):
        with pytest.raises(ValueError):
            project_levels(Decimal("4023"), "high", 0)
