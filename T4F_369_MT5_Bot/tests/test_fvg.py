"""
Unit tests — FVG Detection and Midpoint
"""

import pytest
from decimal import Decimal

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

from t4f369.strategy.models import Candle
from t4f369.strategy.fvg import (
    detect_fvgs,
    first_aligned_fvg,
    has_midpoint_retest,
    is_fvg_violated,
)


def _c(high: float, low: float, close: float, i: int = 0, tf: str = "M1") -> Candle:
    return Candle(
        time=f"2024-01-01T{i:02d}:00:00",
        timeframe=tf,
        open=Decimal(str(close)),
        high=Decimal(str(high)),
        low=Decimal(str(low)),
        close=Decimal(str(close)),
    )


class TestFVGDetection:

    def test_bullish_fvg(self):
        """C3.low > C1.high"""
        candles = [
            _c(100, 90, 95, 0),   # C1 high=100
            _c(104, 101, 103, 1), # C2
            _c(110, 105, 108, 2), # C3 low=105 > C1.high=100 → bullish FVG
        ]
        fvgs = detect_fvgs(candles)
        bulls = [f for f in fvgs if f.direction == "bullish"]
        assert len(bulls) == 1
        assert bulls[0].lower == Decimal("100")
        assert bulls[0].upper == Decimal("105")
        assert bulls[0].midpoint == Decimal("102.5")

    def test_bearish_fvg(self):
        """C3.high < C1.low"""
        candles = [
            _c(100, 90, 95, 0),   # C1 low=90
            _c(89, 85, 87, 1),    # C2
            _c(84, 80, 82, 2),    # C3 high=84 < C1.low=90 → bearish FVG
        ]
        fvgs = detect_fvgs(candles)
        bears = [f for f in fvgs if f.direction == "bearish"]
        assert len(bears) == 1
        assert bears[0].lower == Decimal("84")
        assert bears[0].upper == Decimal("90")
        assert bears[0].midpoint == Decimal("87")

    def test_no_fvg_overlap(self):
        """Overlapping candles — no FVG."""
        candles = [
            _c(100, 90, 95, 0),
            _c(102, 92, 98, 1),
            _c(103, 91, 99, 2),  # C3.low=91 < C1.high=100 → not bullish
        ]
        fvgs = detect_fvgs(candles)
        bulls = [f for f in fvgs if f.direction == "bullish"]
        assert len(bulls) == 0

    def test_first_aligned_fvg(self):
        candles = [
            _c(100, 90, 95, 0),
            _c(104, 101, 103, 1),
            _c(110, 105, 108, 2),  # bullish FVG (third_candle_index=2)
            _c(112, 106, 110, 3),
            _c(115, 110, 113, 4),
            _c(119, 114, 117, 5),  # second bullish FVG maybe
        ]
        fvgs = detect_fvgs(candles)
        # reversal at index 1 → first FVG with third_candle_index > 1
        fvg = first_aligned_fvg(fvgs, reversal_index=1, direction="bullish")
        assert fvg is not None
        assert fvg.third_candle_index > 1

    def test_midpoint_retest_inside(self):
        from t4f369.strategy.models import FVG as FVGModel
        fvg = FVGModel(
            direction="bullish",
            first_candle_index=0,
            third_candle_index=2,
            lower=Decimal("100"),
            upper=Decimal("105"),
            midpoint=Decimal("102.5"),
            formed_at="2024-01-01T00:00:00",
        )
        candle = _c(103, 102, 102.5, 3)
        assert has_midpoint_retest(candle, fvg) is True

    def test_midpoint_retest_miss(self):
        from t4f369.strategy.models import FVG as FVGModel
        fvg = FVGModel(
            direction="bullish",
            first_candle_index=0,
            third_candle_index=2,
            lower=Decimal("100"),
            upper=Decimal("105"),
            midpoint=Decimal("102.5"),
            formed_at="2024-01-01T00:00:00",
        )
        candle = _c(110, 106, 108, 3)  # range doesn't include 102.5
        assert has_midpoint_retest(candle, fvg) is False

    def test_fvg_violated_bullish(self):
        from t4f369.strategy.models import FVG as FVGModel
        fvg = FVGModel(
            direction="bullish",
            first_candle_index=0,
            third_candle_index=2,
            lower=Decimal("100"),
            upper=Decimal("105"),
            midpoint=Decimal("102.5"),
            formed_at="2024-01-01T00:00:00",
        )
        # close below lower → violated
        bad = _c(102, 97, 99, 3)
        assert is_fvg_violated(bad, fvg) is True

        # close above lower → not violated
        good = _c(104, 101, 103, 3)
        assert is_fvg_violated(good, fvg) is False
