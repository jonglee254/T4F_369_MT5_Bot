"""
Unit tests — Liquidity Sweep Detection
"""

import pytest
from decimal import Decimal

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

from t4f369.strategy.models import Candle
from t4f369.strategy.liquidity import detect_bsl_sweep, detect_ssl_sweep


def _c(high: float, low: float, close: float, i: int = 0) -> Candle:
    return Candle(
        time=f"2024-01-01T{i:02d}:00:00",
        timeframe="M15",
        open=Decimal(str(close)),
        high=Decimal(str(high)),
        low=Decimal(str(low)),
        close=Decimal(str(close)),
    )


class TestBSLSweep:

    def test_valid_bsl(self):
        """Wick above, close below level."""
        candle = _c(high=105, low=98, close=99)
        result = detect_bsl_sweep(candle, Decimal("103"), 0)
        assert result is not None
        assert result.direction == "bearish"
        assert result.wick_extreme == Decimal("105")
        assert result.swept_level == Decimal("103")

    def test_no_bsl_no_wick(self):
        candle = _c(high=102, low=98, close=101)
        result = detect_bsl_sweep(candle, Decimal("103"), 0)
        assert result is None

    def test_no_bsl_close_above(self):
        """Wick above but close ABOVE level — not a sweep."""
        candle = _c(high=106, low=100, close=104)
        result = detect_bsl_sweep(candle, Decimal("103"), 0)
        assert result is None


class TestSSLSweep:

    def test_valid_ssl(self):
        """Wick below, close above level."""
        candle = _c(high=100, low=88, close=93)
        result = detect_ssl_sweep(candle, Decimal("91"), 0)
        assert result is not None
        assert result.direction == "bullish"
        assert result.wick_extreme == Decimal("88")
        assert result.swept_level == Decimal("91")

    def test_no_ssl_no_wick(self):
        candle = _c(high=100, low=93, close=97)
        result = detect_ssl_sweep(candle, Decimal("91"), 0)
        assert result is None

    def test_no_ssl_close_below(self):
        """Wick below but close BELOW level — not a sweep."""
        candle = _c(high=93, low=86, close=89)
        result = detect_ssl_sweep(candle, Decimal("91"), 0)
        assert result is None
