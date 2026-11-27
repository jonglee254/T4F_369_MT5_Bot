"""
T4F x 369 — Global Configuration

All configurable parameters live here.
Strategy-derived values and implementation assumptions are
clearly separated.

Do not hardcode secrets (passwords, tokens) in this file.
Use environment variables via .env (loaded by python-dotenv).
"""

from __future__ import annotations

import os
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")


# ---------------------------------------------------------
# INSTRUMENTS
# ---------------------------------------------------------

# Primary instruments for XAUUSD (Forex broker)
XAUUSD_SYMBOL_BASE = "XAUUSD"

# Common broker symbol suffixes to try during resolution
SYMBOL_SUFFIXES: list[str] = [
    "", "m", ".", "+", "-", ".pro", "_", "!", " ",
]

# Deriv MT5 synthetic index symbols (examples — configure per account)
DERIV_SYMBOLS: list[str] = [
    "Volatility 75 Index",
    "Volatility 25 Index",
    "Volatility 50 Index",
    "Volatility 100 Index",
    "Boom 1000 Index",
    "Crash 1000 Index",
    "Step Index",
    "Jump 10 Index",
]


# ---------------------------------------------------------
# TIMEFRAMES
# ---------------------------------------------------------

STRUCTURAL_TIMEFRAME   = "M15"
CONFIRMATION_TIMEFRAME = "M1"

# How many closed candles to retrieve per timeframe
M15_CANDLE_COUNT = 500
M1_CANDLE_COUNT  = 200


# ---------------------------------------------------------
# 369 STRATEGY PARAMETERS
# (ASSUMPTION — values must be validated against source charts)
# ---------------------------------------------------------

# Number of levels to project from each protected swing
NUMBER_OF_LEVELS = 5

# M15 candidate swing detection windows
# ASSUMPTION: not specified by PDF — requires chart validation
M15_LEFT_BARS  = 2
M15_RIGHT_BARS = 2

# M1 candidate swing detection windows
# ASSUMPTION: not specified by PDF — requires chart validation
M1_LEFT_BARS  = 1
M1_RIGHT_BARS = 1

# BSL/SSL sweep tolerance (in price units)
# ASSUMPTION: 0 = exact touch. Adjust per instrument volatility.
SWEEP_TOLERANCE: dict[str, Decimal] = {
    "XAUUSD": Decimal("0.5"),   # e.g. 50 cents on gold
    "DEFAULT": Decimal("0"),
}

# M15 breakout body/range ratio
# ASSUMPTION: not specified by PDF. 0.5 = 50% body minimum.
M15_BREAKOUT_BODY_RATIO = Decimal("0.5")


# ---------------------------------------------------------
# MT5 ACCOUNTS
# (loaded from environment variables — never hardcode)
# ---------------------------------------------------------

ACCOUNTS: list[dict] = [
    {
        "id":       "account_1",
        "label":    os.getenv("MT5_ACCOUNT1_LABEL", "Primary"),
        "login":    int(os.getenv("MT5_ACCOUNT1_LOGIN", "0")),
        "password": os.getenv("MT5_ACCOUNT1_PASSWORD", ""),
        "server":   os.getenv("MT5_ACCOUNT1_SERVER", ""),
        "path":     os.getenv("MT5_ACCOUNT1_PATH", None),
        "type":     os.getenv("MT5_ACCOUNT1_TYPE", "standard"),
        # type: "standard" | "deriv"
    },
    # Add additional accounts below:
    # {
    #     "id":       "account_2",
    #     "label":    os.getenv("MT5_ACCOUNT2_LABEL", "Deriv"),
    #     "login":    int(os.getenv("MT5_ACCOUNT2_LOGIN", "0")),
    #     "password": os.getenv("MT5_ACCOUNT2_PASSWORD", ""),
    #     "server":   os.getenv("MT5_ACCOUNT2_SERVER", ""),
    #     "type":     "deriv",
    # },
]


# ---------------------------------------------------------
# RISK DEFAULTS
# ---------------------------------------------------------

DEFAULT_RISK_PROFILE   = "moderate"
DEFAULT_COMPOUND_MODE  = "equity_compound"

# Safety limits (apply per account)
MAX_DAILY_LOSS_PCT    = Decimal("3.0")
MAX_DRAWDOWN_PCT      = Decimal("10.0")
MAX_OPEN_POSITIONS    = 3
MAX_AGGREGATE_RISK    = Decimal("3.0")
MIN_FREE_MARGIN_PCT   = Decimal("20.0")


# ---------------------------------------------------------
# OPERATING MODE
# ---------------------------------------------------------

# "signal_only" or "auto"
# IMPORTANT: auto mode must be explicitly enabled after demo validation.
OPERATING_MODE = os.getenv("OPERATING_MODE", "signal_only")


# ---------------------------------------------------------
# TELEGRAM
# ---------------------------------------------------------

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID   = os.getenv("TELEGRAM_CHAT_ID", "")
TELEGRAM_ENABLED   = bool(TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID)


# ---------------------------------------------------------
# DASHBOARD
# ---------------------------------------------------------

DASHBOARD_HOST = os.getenv("DASHBOARD_HOST", "127.0.0.1")
DASHBOARD_PORT = int(os.getenv("DASHBOARD_PORT", "8050"))


# ---------------------------------------------------------
# LOGGING
# ---------------------------------------------------------

LOG_LEVEL  = os.getenv("LOG_LEVEL", "INFO")
LOG_FILE   = os.getenv("LOG_FILE", "logs/t4f369_bot.log")
