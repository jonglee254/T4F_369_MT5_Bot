"""
Unit tests — Swing Detection and BOS Confirmation
"""

import pytest
from decimal import Decimal

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

from t4f369.strategy.models import Candle
from t4f369.strategy.protected_swings import (
    find_candidate_swings,
    find_bullish_bos,
    find_bearish_bos,
    find_protected_swing_low,
    find_protected_swing_high,
)


def _c(high: float, low: float, close: float, i: int = 0) -> Candle:
    """Helper: create a simple candle."""
    return Candle(
        time=f"2024-01-01T{i:02d}:00:00",
        timeframe="M15",
        open=Decimal(str(close)),
        high=Decimal(str(high)),
        low=Decimal(str(low)),
        close=Decimal(str(close)),
    )


class TestCandidateSwings:

    def test_basic_swing_high(self):
        candles = [
            _c(100, 90, 95, 0),
            _c(102, 91, 96, 1),
            _c(110, 92, 108, 2),   # swing high
            _c(103, 90, 101, 3),
            _c(101, 89, 100, 4),
        ]
        swings = find_candidate_swings(candles, left_bars=1, right_bars=1)
        highs = [s for s in swings if s.kind == "high"]
        assert any(s.index == 2 and s.price == Decimal("110") for s in highs)

    def test_basic_swing_low(self):
        candles = [
            _c(100, 90, 95, 0),
            _c(99, 85, 93, 1),
            _c(97, 80, 82, 2),   # swing low
            _c(100, 86, 95, 3),
            _c(103, 90, 101, 4),
        ]
        swings = find_candidate_swings(candles, left_bars=1, right_bars=1)
        lows = [s for s in swings if s.kind == "low"]
        assert any(s.index == 2 and s.price == Decimal("80") for s in lows)

    def test_no_future_data_used(self):
        # With right_bars=2, the last 2 candles must not produce swings
        candles = [_c(100 + i, 90 + i, 95 + i, i) for i in range(5)]
        swings = find_candidate_swings(candles, left_bars=1, right_bars=2)
        # Indices 3 and 4 must not appear (insufficient right bars)
        assert all(s.index < 3 for s in swings)


class TestBOSDetection:

    def test_bullish_bos(self):
        pivot = find_candidate_swings(
            [_c(100, 90, 95, 0), _c(110, 95, 108, 1), _c(105, 93, 100, 2)],
            left_bars=1, right_bars=1,
        )
        highs = [s for s in pivot if s.kind == "high"]
        if not highs:
            pytest.skip("No swing high found — adjust test candles.")

        swing_high = highs[0]

        # Candles that then close above swing_high
        extended = [
            _c(100, 90, 95, 0),
            _c(110, 95, 108, 1),
            _c(105, 93, 100, 2),
            _c(112, 98, 111, 3),  # close > 110 -> BOS
        ]
        bos = find_bullish_bos(extended, swing_high)
        assert bos == 3

    def test_bearish_bos(self):
        from t4f369.strategy.models import Swing
        swing_low = Swing(1, Decimal("85"), "low", "2024-01-01T01:00:00")
        candles = [
            _c(100, 90, 95, 0),
            _c(90,  85, 88, 1),
            _c(88,  83, 84, 2),  # close < 85 -> BOS
        ]
        bos = find_bearish_bos(candles, swing_low)
        assert bos == 2


class TestProtectedSwings:

    def _make_bullish_sequence(self) -> list[Candle]:
        """
        Construct a minimal sequence where a low is 'protected':
          - Swing low at index 1
          - Swing high at index 3
          - BOS (close above swing high) at index 5
          - No close below the low between 1 and 5
        """
        return [
            _c(100, 90, 95, 0),   # 0
            _c(97,  80, 83, 1),   # 1  swing low candidate (low=80)
            _c(100, 85, 98, 2),   # 2
            _c(110, 95, 108, 3),  # 3  swing high candidate (high=110)
            _c(107, 93, 105, 4),  # 4
            _c(115, 100, 112, 5), # 5  BOS: close > 110
            _c(113, 99, 111, 6),  # 6  right confirmation
        ]

    def test_protected_low_found(self):
        candles = self._make_bullish_sequence()
        swings = find_candidate_swings(candles, left_bars=1, right_bars=1)
        prot = find_protected_swing_low(candles, swings)
        assert prot is not None
        assert prot.kind == "low"

    def test_protected_high_found(self):
        # Mirror: bearish sequence
        candles = [
            _c(110, 100, 105, 0),
            _c(120, 110, 118, 1), # swing high
            _c(115, 108, 110, 2),
            _c(108, 95,  97, 3),  # swing low
            _c(100, 88,  90, 4),
            _c(93,  82,  84, 5),  # BOS: close < 95
            _c(91,  80,  82, 6),
        ]
        swings = find_candidate_swings(candles, left_bars=1, right_bars=1)
        prot = find_protected_swing_high(candles, swings)
        assert prot is not None
        assert prot.kind == "high"
