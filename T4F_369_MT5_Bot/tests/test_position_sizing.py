"""
Unit tests — Position Sizing and Risk Engine
"""

import pytest
from decimal import Decimal

import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

from t4f369.risk.position_sizing import (
    RiskEngine,
    RiskProfile,
    CompoundMode,
    RISK_PERCENT,
)


def _engine(**kwargs) -> RiskEngine:
    defaults = dict(
        account_id="test",
        profile=RiskProfile.MODERATE,
        compound_mode=CompoundMode.EQUITY_COMPOUND,
        initial_equity=Decimal("10000"),
        max_daily_loss_pct=Decimal("3.0"),
        max_drawdown_pct=Decimal("10.0"),
        max_positions=3,
        max_aggregate_risk=Decimal("3.0"),
        min_free_margin_pct=Decimal("20.0"),
    )
    defaults.update(kwargs)
    return RiskEngine(**defaults)


class TestRiskPercents:

    def test_risk_percents(self):
        assert RISK_PERCENT[RiskProfile.SAFE]          == Decimal("0.25")
        assert RISK_PERCENT[RiskProfile.MODERATE]      == Decimal("0.50")
        assert RISK_PERCENT[RiskProfile.VIGOROUS]      == Decimal("1.00")
        assert RISK_PERCENT[RiskProfile.VERY_VIGOROUS] == Decimal("1.50")


class TestPositionSizing:

    def _std_kwargs(self) -> dict:
        return dict(
            current_equity   = Decimal("10000"),
            entry_price      = Decimal("2000"),
            stop_loss_price  = Decimal("1990"),
            tick_size        = Decimal("0.01"),
            tick_value       = Decimal("1.0"),
            contract_size    = Decimal("100"),
            min_volume       = Decimal("0.01"),
            max_volume       = Decimal("100"),
            volume_step      = Decimal("0.01"),
            free_margin      = Decimal("8000"),
        )

    def test_valid_calculation(self):
        eng = _engine()
        result = eng.calculate_position_size(**self._std_kwargs())
        assert result.valid is True
        assert result.volume > 0

    def test_zero_stop_distance(self):
        eng = _engine()
        kwargs = self._std_kwargs()
        kwargs["stop_loss_price"] = kwargs["entry_price"]
        result = eng.calculate_position_size(**kwargs)
        assert result.valid is False

    def test_low_free_margin_rejected(self):
        eng = _engine()
        kwargs = self._std_kwargs()
        kwargs["free_margin"] = Decimal("100")  # only 1% free margin
        result = eng.calculate_position_size(**kwargs)
        assert result.valid is False
        assert any("margin" in w.lower() for w in result.warnings)

    def test_daily_loss_limit(self):
        eng = _engine(max_daily_loss_pct=Decimal("3.0"))
        eng._daily_loss = Decimal("400")  # simulate $400 loss on $10k = 4% > 3%
        result = eng.calculate_position_size(**self._std_kwargs())
        assert result.valid is False
        assert any("daily" in w.lower() for w in result.warnings)

    def test_max_positions_limit(self):
        eng = _engine(max_positions=2)
        eng._open_positions_risk = [Decimal("0.5"), Decimal("0.5")]
        result = eng.calculate_position_size(**self._std_kwargs())
        assert result.valid is False

    def test_fixed_initial_equity_mode(self):
        eng = _engine(
            compound_mode=CompoundMode.FIXED_INITIAL,
            initial_equity=Decimal("10000"),
        )
        kwargs = self._std_kwargs()
        kwargs["current_equity"] = Decimal("12000")  # grown equity
        result = eng.calculate_position_size(**kwargs)
        # Risk should be based on initial 10000, not 12000
        assert result.base_equity == Decimal("10000")
        assert result.valid is True
