"""
T4F x 369 MT5 Bot — Main Entry Point

Operating modes:
  signal_only  :  Analyse market, generate signals, send Telegram alerts.
                  No orders are submitted.
  auto         :  As above plus order submission.
                  DISABLED until demo validation is complete.

Supported platforms:
  - Standard MT5 brokers (XAUUSD, Forex pairs, etc.)
  - Deriv MT5 (Synthetic Indices: Volatility 75, Boom/Crash, etc.)

Usage:
  python main.py [--mode signal_only|auto] [--account account_id]
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from decimal import Decimal
from pathlib import Path

# ---------------------------------------------------------------------------
# Logging setup (must happen before any module imports that use logger)
# ---------------------------------------------------------------------------

def _setup_logging(log_level: str, log_file: str) -> None:
    Path(log_file).parent.mkdir(parents=True, exist_ok=True)
    handlers = [
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(log_file, encoding="utf-8"),
    ]
    logging.basicConfig(
        level=getattr(logging, log_level.upper(), logging.INFO),
        format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
        handlers=handlers,
    )


# ---------------------------------------------------------------------------
# Imports (after logging configured)
# ---------------------------------------------------------------------------

from config.settings import (
    ACCOUNTS,
    OPERATING_MODE,
    LOG_LEVEL,
    LOG_FILE,
    M15_CANDLE_COUNT,
    M1_CANDLE_COUNT,
    STRUCTURAL_TIMEFRAME,
    CONFIRMATION_TIMEFRAME,
    XAUUSD_SYMBOL_BASE,
    DERIV_SYMBOLS,
    SWEEP_TOLERANCE,
    M15_LEFT_BARS,
    M15_RIGHT_BARS,
    M1_LEFT_BARS,
    M1_RIGHT_BARS,
    NUMBER_OF_LEVELS,
    M15_BREAKOUT_BODY_RATIO,
    TELEGRAM_BOT_TOKEN,
    TELEGRAM_CHAT_ID,
    TELEGRAM_ENABLED,
)

from t4f369.market_data.mt5_data import MT5DataAdapter
from t4f369.strategy.signal_engine import SignalEngine
from t4f369.strategy.models import SetupStatus
from t4f369.notifications.telegram import TelegramNotifier

logger = logging.getLogger("t4f369.main")

POLL_INTERVAL_SECONDS = 60  # scan every 60 seconds


# ---------------------------------------------------------------------------
# PER-ACCOUNT SESSION
# ---------------------------------------------------------------------------

class BotSession:
    """
    Manages one MT5 account: data retrieval → signal engine → notifications.
    """

    def __init__(self, account_cfg: dict, mode: str) -> None:
        self.cfg       = account_cfg
        self.mode      = mode
        self.account_id = account_cfg["id"]
        self.account_type = account_cfg.get("type", "standard")

        self.adapter = MT5DataAdapter(
            login    = account_cfg["login"],
            password = account_cfg["password"],
            server   = account_cfg["server"],
            path     = account_cfg.get("path"),
        )

        self.notifier = TelegramNotifier(
            token   = TELEGRAM_BOT_TOKEN,
            chat_id = TELEGRAM_CHAT_ID,
            enabled = TELEGRAM_ENABLED,
        )

        # Build instrument list based on account type
        if self.account_type == "deriv":
            self.instruments = DERIV_SYMBOLS
        else:
            self.instruments = [XAUUSD_SYMBOL_BASE]

        # One signal engine per instrument
        self.engines: dict[str, SignalEngine] = {}

    def connect(self) -> bool:
        ok = self.adapter.connect()
        if ok:
            info = self.adapter.account_info()
            self.notifier.mt5_connected(
                self.account_id,
                info.get("company", "unknown"),
            )
        return ok

    def _get_or_create_engine(self, symbol: str) -> SignalEngine:
        if symbol not in self.engines:
            tol = SWEEP_TOLERANCE.get(
                symbol, SWEEP_TOLERANCE.get("DEFAULT", Decimal("0"))
            )
            self.engines[symbol] = SignalEngine(
                instrument       = symbol,
                account_id       = self.account_id,
                number_of_levels = NUMBER_OF_LEVELS,
                m15_left_bars    = M15_LEFT_BARS,
                m15_right_bars   = M15_RIGHT_BARS,
                m1_left_bars     = M1_LEFT_BARS,
                m1_right_bars    = M1_RIGHT_BARS,
                sweep_tolerance  = tol,
                m15_body_ratio   = M15_BREAKOUT_BODY_RATIO,
            )
        return self.engines[symbol]

    def run_cycle(self) -> None:
        """Run one market-analysis cycle across all instruments."""

        for base_symbol in self.instruments:
            # Resolve broker symbol
            symbol = self.adapter.resolve_symbol(base_symbol)
            if symbol is None:
                logger.warning("Symbol '%s' unavailable — skipping.", base_symbol)
                continue

            try:
                m15 = self.adapter.get_closed_candles(
                    symbol, STRUCTURAL_TIMEFRAME, M15_CANDLE_COUNT
                )
                m1 = self.adapter.get_closed_candles(
                    symbol, CONFIRMATION_TIMEFRAME, M1_CANDLE_COUNT
                )
            except RuntimeError as err:
                logger.error("Data error for %s: %s", symbol, err)
                continue

            engine = self._get_or_create_engine(symbol)
            record = engine.process(m15, m1)

            if record is None:
                logger.debug("[%s] No developing setup.", symbol)
                continue

            logger.info(
                "[%s]  Stage: %-30s  Setup: %s",
                symbol, record.status.value, record.setup_id,
            )

            # Send stage-specific notifications
            self._notify(record)

    def _notify(self, record) -> None:
        """Send Telegram alert for new signal stages."""
        s = record.status

        if s == SetupStatus.LIQUIDITY_SWEEP and record.sweep:
            sw = record.sweep
            if sw.direction == "bearish":
                self.notifier.bsl_sweep(
                    record.instrument,
                    sw.swept_level, sw.wick_extreme, sw.close, sw.time,
                )
            else:
                self.notifier.ssl_sweep(
                    record.instrument,
                    sw.swept_level, sw.wick_extreme, sw.close, sw.time,
                )

        elif s == SetupStatus.CONFIRMED_M1_REVERSAL:
            self.notifier.m1_reversal(
                record.instrument,
                record.m1_reversal_direction or "unknown",
                record.m1_reversal_time or "—",
            )

        elif s == SetupStatus.WAIT_MIDPOINT and record.fvg:
            fvg = record.fvg
            self.notifier.fvg_detected(
                record.instrument,
                fvg.direction, fvg.lower, fvg.upper,
                fvg.midpoint, fvg.formed_at,
            )

        elif s == SetupStatus.CONFIRMED_SIGNAL:
            self.notifier.confirmed_signal(
                record.instrument,
                record.m1_reversal_direction or "unknown",
                record.proposed_entry or Decimal("0"),
                record.proposed_stop_loss or Decimal("0"),
                record.setup_id,
            )
            if self.mode == "auto":
                logger.warning(
                    "AUTO mode active — order submission not yet "
                    "implemented. Demo validation required first."
                )

        elif s == SetupStatus.INVALIDATED:
            self.notifier.setup_invalidated(
                record.instrument,
                record.invalidation_reason or "Unknown reason.",
                record.setup_id,
            )


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="T4F x 369 MT5 Bot")
    p.add_argument(
        "--mode",
        choices=["signal_only", "auto"],
        default=OPERATING_MODE,
        help="Operating mode (default: signal_only).",
    )
    p.add_argument(
        "--account",
        default=None,
        help="Account ID to run (default: all configured accounts).",
    )
    return p.parse_args()


def main() -> None:
    args = parse_args()
    _setup_logging(LOG_LEVEL, LOG_FILE)

    if args.mode == "auto":
        logger.warning(
            "AUTO mode requested. "
            "Live execution is NOT enabled until demo validation is complete. "
            "Running in signal-only mode."
        )
        args.mode = "signal_only"

    logger.info("T4F x 369 Bot starting — mode: %s", args.mode)

    # Filter accounts
    accounts = ACCOUNTS
    if args.account:
        accounts = [a for a in ACCOUNTS if a["id"] == args.account]
        if not accounts:
            logger.error("No account found with id '%s'.", args.account)
            sys.exit(1)

    # Create sessions
    sessions: list[BotSession] = []
    for acc in accounts:
        if acc["login"] == 0:
            logger.warning(
                "Account '%s' has no login configured — skipping.",
                acc["id"],
            )
            continue
        session = BotSession(acc, args.mode)
        if session.connect():
            sessions.append(session)
        else:
            logger.error(
                "Failed to connect account '%s'.", acc["id"]
            )

    if not sessions:
        logger.error("No MT5 sessions established. Exiting.")
        sys.exit(1)

    # Notify start
    for s in sessions:
        s.notifier.bot_started()

    # Main loop
    try:
        while True:
            for session in sessions:
                if not session.adapter.is_connected():
                    logger.warning(
                        "Account '%s' disconnected — reconnecting…",
                        session.account_id,
                    )
                    session.notifier.mt5_disconnected(session.account_id)
                    session.adapter.reconnect()

                session.run_cycle()

            logger.debug("Cycle complete. Sleeping %ds.", POLL_INTERVAL_SECONDS)
            time.sleep(POLL_INTERVAL_SECONDS)

    except KeyboardInterrupt:
        logger.info("Shutdown requested by user.")

    finally:
        for s in sessions:
            s.adapter.disconnect()
        logger.info("T4F x 369 Bot stopped.")


if __name__ == "__main__":
    main()
