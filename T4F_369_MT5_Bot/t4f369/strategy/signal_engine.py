"""
T4F x 369 — Complete Signal Engine (State Machine)

This is the central orchestrator that sequences all strategy
stages into a single, auditable, state-driven setup tracker.

Eight-stage workflow (from PDF):
  1. IDENTIFY_SWING            — Protected swing on M15.
  2. CALCULATE_LEVELS          — Project 369 levels.
  3. WAIT_M15_INTERACTION      — Monitor level reactions.
  4. LIQUIDITY_SWEEP           — BSL / SSL detected.
     (or VALID_BREAKOUT)
  5. WAIT_M1_CONFIRMATION      — Move to M1; wait for reversal.
  6. CONFIRMED_M1_REVERSAL     — M1 BOS confirmed.
  7. FIND_FVG                  — First aligned FVG after reversal.
  8. WAIT_MIDPOINT             — Entry at 50% midpoint retracement.

A signal is only CONFIRMED_SIGNAL after all eight stages pass.
Skipping any stage is not permitted.

MULTI-INSTRUMENT / MULTI-BROKER:
  The engine is instantiated per instrument per account.
  Caller supplies candles; the engine is stateless between calls
  except for the SignalRecord it carries.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Optional

from t4f369.strategy.models import (
    Candle, Direction, NumericalLevel, SetupStatus, SignalRecord, Swing,
)
from t4f369.strategy.numerical_369 import project_levels
from t4f369.strategy.protected_swings import find_candidate_swings
from t4f369.strategy.protected_swings import (
    find_protected_swing_low,
    find_protected_swing_high,
)
from t4f369.strategy.liquidity import detect_bsl_sweep, detect_ssl_sweep
from t4f369.strategy.level_interaction import (
    scan_level_interactions,
    LevelInteraction,
)
from t4f369.strategy.market_structure import (
    check_m1_bearish_reversal,
    check_m1_bullish_reversal,
)
from t4f369.strategy.fvg import (
    detect_fvgs,
    first_aligned_fvg,
    has_midpoint_retest,
    is_fvg_violated,
)


@dataclass
class SignalEngine:
    """
    Per-instrument signal engine.

    Instantiate one engine per (instrument, account) pair.

    Args:
        instrument         : e.g. "XAUUSD", "EURUSD", "Volatility 75".
        account_id         : Identifier for the trading account.
        number_of_levels   : How many 369 levels to project.
        m15_left_bars      : M15 swing detection left window.
        m15_right_bars     : M15 swing detection right window.
        m1_left_bars       : M1 swing detection left window.
        m1_right_bars      : M1 swing detection right window.
        sweep_tolerance    : Price tolerance for sweep detection.
        m15_body_ratio     : Min body ratio for M15 breakout classification.
    """
    instrument: str
    account_id: str
    number_of_levels: int = 5
    m15_left_bars: int = 2
    m15_right_bars: int = 2
    m1_left_bars: int = 1
    m1_right_bars: int = 1
    sweep_tolerance: Decimal = Decimal("0")
    m15_body_ratio: Decimal = Decimal("0.5")

    # Internal live state
    _record: Optional[SignalRecord] = field(default=None, repr=False)
    _m15_swings: list[Swing] = field(default_factory=list, repr=False)
    _m15_levels: list[NumericalLevel] = field(default_factory=list, repr=False)

    # ---------------------------------------------------------
    # PUBLIC: process new closed M15 and M1 candles
    # ---------------------------------------------------------

    def process(
        self,
        m15_candles: list[Candle],
        m1_candles: list[Candle],
    ) -> Optional[SignalRecord]:
        """
        Feed closed candle data to the engine.

        Args:
            m15_candles : All closed M15 candles (chronological).
            m1_candles  : All closed M1 candles (chronological).

        Returns the current SignalRecord (may be None if no setup
        is developing yet).
        """
        # Always refresh structure from the latest M15 data
        self._identify_swing(m15_candles)

        if self._record is None:
            return None

        status = self._record.status

        if status == SetupStatus.CALCULATE_LEVELS:
            self._calculate_levels()

        if status == SetupStatus.WAIT_M15_INTERACTION:
            self._scan_interactions(m15_candles)

        if status in (
            SetupStatus.LIQUIDITY_SWEEP,
            SetupStatus.VALID_BREAKOUT,
        ):
            self._wait_m1_reversal(m15_candles, m1_candles)

        if status == SetupStatus.CONFIRMED_M1_REVERSAL:
            self._find_fvg(m1_candles)

        if status == SetupStatus.FIND_FVG:
            self._find_fvg(m1_candles)

        if status == SetupStatus.WAIT_MIDPOINT:
            self._check_midpoint(m1_candles)

        return self._record

    # ---------------------------------------------------------
    # STAGE 1 — Identify protected swing
    # ---------------------------------------------------------

    def _identify_swing(self, m15_candles: list[Candle]) -> None:
        swings = find_candidate_swings(
            m15_candles,
            self.m15_left_bars,
            self.m15_right_bars,
        )

        # Try bearish setup (protected high)
        prot_high = find_protected_swing_high(m15_candles, swings)
        # Try bullish setup (protected low)
        prot_low  = find_protected_swing_low(m15_candles, swings)

        # If no current record or current is finished, start fresh
        if self._record is None or self._record.status in (
            SetupStatus.CONFIRMED_SIGNAL,
            SetupStatus.INVALIDATED,
            SetupStatus.EXPIRED,
        ):
            self._m15_swings = swings

            if prot_high is not None:
                self._start_record(prot_high, "high")
            elif prot_low is not None:
                self._start_record(prot_low, "low")

    def _start_record(self, swing: Swing, swing_type: str) -> None:
        from t4f369.strategy.numerical_369 import digital_root, numerical_step as num_step
        root, step = num_step(swing.price)
        self._record = SignalRecord(
            setup_id=str(uuid.uuid4())[:8],
            instrument=self.instrument,
            reference_swing=swing,
            digital_root=root,
            numerical_step=step,
            status=SetupStatus.CALCULATE_LEVELS,
            assumptions_applied=[
                f"M15 swing window: left={self.m15_left_bars}, right={self.m15_right_bars}",
                "BOS confirmed by candle close (not wick).",
            ],
        )

    # ---------------------------------------------------------
    # STAGE 2 — Calculate 369 levels
    # ---------------------------------------------------------

    def _calculate_levels(self) -> None:
        r = self._record
        if r is None or r.reference_swing is None:
            return

        swing = r.reference_swing
        ref_type = swing.kind  # "high" or "low"

        self._m15_levels = project_levels(
            swing.price, ref_type, self.number_of_levels
        )

        self._record = SignalRecord(
            **{**r.__dict__,
               "status": SetupStatus.WAIT_M15_INTERACTION}
        )

    # ---------------------------------------------------------
    # STAGE 3 — Scan M15 level interactions
    # ---------------------------------------------------------

    def _scan_interactions(self, m15_candles: list[Candle]) -> None:
        r = self._record
        if r is None or not self._m15_levels:
            return

        interactions = scan_level_interactions(
            m15_candles,
            self._m15_levels,
            self.m15_body_ratio,
        )

        # Look for the most recent sweep
        sweeps = [i for i in interactions if i.interaction_type == "sweep"]
        if sweeps:
            latest = max(sweeps, key=lambda i: i.candle_index)
            candle = m15_candles[latest.candle_index]

            # Determine sweep direction from price action
            if candle.high > latest.level.price and candle.close < latest.level.price:
                direction: Direction = "bearish"
                sweep = detect_bsl_sweep(
                    candle, latest.level.price,
                    latest.candle_index, self.sweep_tolerance,
                )
            else:
                direction = "bullish"
                sweep = detect_ssl_sweep(
                    candle, latest.level.price,
                    latest.candle_index, self.sweep_tolerance,
                )

            if sweep:
                self._record = SignalRecord(
                    **{**r.__dict__,
                       "m15_interaction_type": "sweep",
                       "liquidity_level": latest.level.price,
                       "numerical_level": latest.level,
                       "sweep": sweep,
                       "m1_reversal_direction": direction,
                       "status": SetupStatus.LIQUIDITY_SWEEP}
                )
                return

        # Look for breakout
        breakouts = [i for i in interactions if i.interaction_type == "breakout"]
        if breakouts:
            latest = max(breakouts, key=lambda i: i.candle_index)
            self._record = SignalRecord(
                **{**r.__dict__,
                   "m15_interaction_type": "breakout",
                   "numerical_level": latest.level,
                   "status": SetupStatus.VALID_BREAKOUT}
            )

    # ---------------------------------------------------------
    # STAGE 4-5 — Wait for M1 reversal
    # ---------------------------------------------------------

    def _wait_m1_reversal(
        self,
        m15_candles: list[Candle],
        m1_candles: list[Candle],
    ) -> None:
        r = self._record
        if r is None or not m1_candles:
            return

        direction = r.m1_reversal_direction
        if direction is None:
            return

        # Find first M1 candle after the sweep
        sweep_time = r.sweep.time if r.sweep else None
        start_m1_idx = 0

        if sweep_time:
            for i, c in enumerate(m1_candles):
                if c.time >= sweep_time:
                    start_m1_idx = i
                    break

        if direction == "bearish":
            result = check_m1_bearish_reversal(
                m1_candles, start_m1_idx,
                self.m1_left_bars, self.m1_right_bars,
            )
        else:
            result = check_m1_bullish_reversal(
                m1_candles, start_m1_idx,
                self.m1_left_bars, self.m1_right_bars,
            )

        if result.confirmed:
            self._record = SignalRecord(
                **{**r.__dict__,
                   "m1_reversal_direction": result.direction,
                   "m1_reversal_time": result.bos_candle_time,
                   "m1_reversal_bos_index": result.bos_candle_index,
                   "status": SetupStatus.CONFIRMED_M1_REVERSAL}
            )

    # ---------------------------------------------------------
    # STAGE 6 — Find first aligned FVG
    # ---------------------------------------------------------

    def _find_fvg(self, m1_candles: list[Candle]) -> None:
        r = self._record
        if r is None:
            return

        bos_idx = r.m1_reversal_bos_index
        direction = r.m1_reversal_direction

        if bos_idx is None or direction is None:
            return

        fvgs = detect_fvgs(m1_candles, timeframe="M1")
        fvg = first_aligned_fvg(fvgs, bos_idx, direction)

        if fvg is None:
            return  # wait for more M1 candles

        self._record = SignalRecord(
            **{**r.__dict__,
               "fvg": fvg,
               "proposed_entry": fvg.midpoint,
               "status": SetupStatus.WAIT_MIDPOINT}
        )

    # ---------------------------------------------------------
    # STAGE 7 — Midpoint retest
    # ---------------------------------------------------------

    def _check_midpoint(self, m1_candles: list[Candle]) -> None:
        r = self._record
        if r is None or r.fvg is None:
            return

        fvg = r.fvg

        for i in range(fvg.third_candle_index + 1, len(m1_candles)):
            candle = m1_candles[i]

            # Check FVG violation first
            if is_fvg_violated(candle, fvg):
                self._record = SignalRecord(
                    **{**r.__dict__,
                       "status": SetupStatus.INVALIDATED,
                       "invalidation_reason": "FVG violated before midpoint retest."}
                )
                return

            if has_midpoint_retest(candle, fvg):
                self._record = SignalRecord(
                    **{**r.__dict__,
                       "midpoint_touched": True,
                       "midpoint_touch_time": candle.time,
                       "status": SetupStatus.CONFIRMED_SIGNAL,
                       "signal_timestamp": candle.time}
                )
                return

    # ---------------------------------------------------------
    # Utility
    # ---------------------------------------------------------

    def reset(self) -> None:
        """Reset the engine to start tracking a fresh setup."""
        self._record = None
        self._m15_swings = []
        self._m15_levels = []

    @property
    def current_signal(self) -> Optional[SignalRecord]:
        return self._record
