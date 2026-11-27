"""
T4F x 369 — MT5 Market Data Adapter

Supports both standard MetaTrader 5 brokers AND Deriv MT5 accounts.

Responsibilities:
  - Connect / disconnect / reconnect MT5.
  - Detect broker-specific symbol suffixes (e.g. XAUUSDm, GOLD, etc.).
  - Retrieve closed M15 and M1 candles.
  - Exclude the live (unfinished) candle.
  - Convert MT5 OHLC arrays to Candle dataclasses with Decimal prices.
  - Detect missing candle gaps.
  - Handle Deriv-specific quirks (synthetic indices, Volatility symbols).

SAFETY RULES:
  - Never include the unfinished current candle in strategy calculations.
  - Never use future data in historical replay (backtesting flag).
  - Log and raise on MT5 errors rather than silently returning empty data.

ASSUMPTION — Symbol suffix detection:
  Broker suffix lists are configurable in config/settings.py.
  The defaults cover common patterns but must be validated per broker.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

try:
    import MetaTrader5 as mt5
    MT5_AVAILABLE = True
except ImportError:
    MT5_AVAILABLE = False

from t4f369.strategy.models import Candle

logger = logging.getLogger(__name__)

# Common Deriv synthetic index symbol patterns
DERIV_SYNTHETIC_PREFIXES = (
    "Volatility",
    "V75",
    "V25",
    "V50",
    "V100",
    "Boom",
    "Crash",
    "Step",
    "Jump",
    "Range Break",
    "DEX",
)

# Timeframe map: string label -> MT5 constant
_TF_MAP: dict[str, int] = {}


def _build_tf_map() -> dict[str, int]:
    if not MT5_AVAILABLE:
        return {}
    return {
        "M1":  mt5.TIMEFRAME_M1,
        "M5":  mt5.TIMEFRAME_M5,
        "M15": mt5.TIMEFRAME_M15,
        "M30": mt5.TIMEFRAME_M30,
        "H1":  mt5.TIMEFRAME_H1,
        "H4":  mt5.TIMEFRAME_H4,
        "D1":  mt5.TIMEFRAME_D1,
    }


class MT5DataAdapter:
    """
    Read-only MT5 market data provider.

    Supports standard broker accounts and Deriv MT5 synthetic accounts.

    Usage:
        adapter = MT5DataAdapter(login=12345, password="...",
                                 server="ICMarkets-Demo01")
        adapter.connect()
        m15 = adapter.get_closed_candles("XAUUSD", "M15", 500)
        adapter.disconnect()
    """

    def __init__(
        self,
        login: int,
        password: str,
        server: str,
        path: Optional[str] = None,
        timeout_ms: int = 60_000,
        max_retries: int = 3,
        retry_delay_s: float = 5.0,
    ) -> None:
        self.login       = login
        self.password    = password
        self.server      = server
        self.path        = path
        self.timeout_ms  = timeout_ms
        self.max_retries = max_retries
        self.retry_delay = retry_delay_s
        self._connected  = False

    # ---------------------------------------------------------
    # CONNECTION
    # ---------------------------------------------------------

    def connect(self) -> bool:
        """
        Initialize MT5 and log in.  Retries up to max_retries times.
        Returns True on success.
        """
        if not MT5_AVAILABLE:
            raise RuntimeError(
                "MetaTrader5 package is not installed. "
                "Run: pip install MetaTrader5"
            )

        global _TF_MAP
        _TF_MAP = _build_tf_map()

        for attempt in range(1, self.max_retries + 1):
            logger.info(
                "MT5 connect attempt %d/%d  server=%s  login=%d",
                attempt, self.max_retries, self.server, self.login,
            )

            init_kwargs: dict = dict(
                login=self.login,
                password=self.password,
                server=self.server,
                timeout=self.timeout_ms,
            )
            if self.path:
                init_kwargs["path"] = self.path

            if mt5.initialize(**init_kwargs):
                info = mt5.account_info()
                if info:
                    logger.info(
                        "MT5 connected — account=%d  broker=%s  balance=%.2f",
                        info.login, info.company, info.balance,
                    )
                    self._connected = True
                    return True

            err = mt5.last_error()
            logger.warning("MT5 init failed: %s", err)

            if attempt < self.max_retries:
                time.sleep(self.retry_delay)

        logger.error("MT5 connection failed after %d attempts.", self.max_retries)
        return False

    def disconnect(self) -> None:
        if MT5_AVAILABLE and self._connected:
            mt5.shutdown()
            self._connected = False
            logger.info("MT5 disconnected.")

    def is_connected(self) -> bool:
        if not MT5_AVAILABLE or not self._connected:
            return False
        return mt5.terminal_info() is not None

    def reconnect(self) -> bool:
        logger.info("Attempting MT5 reconnect...")
        self.disconnect()
        time.sleep(self.retry_delay)
        return self.connect()

    # ---------------------------------------------------------
    # SYMBOL RESOLUTION
    # ---------------------------------------------------------

    def resolve_symbol(self, base_symbol: str) -> Optional[str]:
        """
        Find the actual broker symbol for a base name.

        Checks the base name first, then common suffixes.
        Returns None if the symbol is unavailable.
        """
        if not self.is_connected():
            raise RuntimeError("MT5 is not connected.")

        # Try exact match first
        if mt5.symbol_info(base_symbol) is not None:
            if mt5.symbol_select(base_symbol, True):
                return base_symbol

        # Try common suffixes
        from config.settings import SYMBOL_SUFFIXES
        for suffix in SYMBOL_SUFFIXES:
            candidate = base_symbol + suffix
            if mt5.symbol_info(candidate) is not None:
                if mt5.symbol_select(candidate, True):
                    logger.info(
                        "Symbol '%s' resolved as '%s'.",
                        base_symbol, candidate,
                    )
                    return candidate

        logger.error("Symbol '%s' not found on this broker.", base_symbol)
        return None

    def is_deriv_synthetic(self, symbol: str) -> bool:
        """Return True if the symbol is a Deriv synthetic index."""
        return any(
            symbol.startswith(prefix)
            for prefix in DERIV_SYNTHETIC_PREFIXES
        )

    # ---------------------------------------------------------
    # CANDLE RETRIEVAL
    # ---------------------------------------------------------

    def get_closed_candles(
        self,
        symbol: str,
        timeframe_label: str,
        count: int,
    ) -> list[Candle]:
        """
        Retrieve `count` closed candles for `symbol` on `timeframe_label`.

        The live (unfinished) candle is automatically excluded.

        Args:
            symbol          : Resolved broker symbol string.
            timeframe_label : "M1", "M15", "H1", etc.
            count           : Number of closed candles to retrieve.

        Returns list of Candle objects in chronological order.
        Raises RuntimeError on MT5 error.
        """
        if not self.is_connected():
            raise RuntimeError("MT5 is not connected.")

        tf = _TF_MAP.get(timeframe_label)
        if tf is None:
            raise ValueError(
                f"Unknown timeframe label: '{timeframe_label}'. "
                f"Valid options: {list(_TF_MAP.keys())}"
            )

        # Request count+1 so we can drop the live candle
        rates = mt5.copy_rates_from_pos(symbol, tf, 0, count + 1)

        if rates is None or len(rates) == 0:
            err = mt5.last_error()
            raise RuntimeError(
                f"MT5 returned no data for {symbol} {timeframe_label}: {err}"
            )

        # Drop last candle (live / unfinished)
        closed = rates[:-1]

        candles = []
        for r in closed:
            ts = datetime.fromtimestamp(r["time"], tz=timezone.utc)
            candles.append(
                Candle(
                    time=ts.isoformat(),
                    timeframe=timeframe_label,
                    open=Decimal(str(r["open"])),
                    high=Decimal(str(r["high"])),
                    low=Decimal(str(r["low"])),
                    close=Decimal(str(r["close"])),
                )
            )

        self._check_for_gaps(candles, timeframe_label)
        return candles

    # ---------------------------------------------------------
    # GAP DETECTION
    # ---------------------------------------------------------

    def _check_for_gaps(
        self, candles: list[Candle], timeframe_label: str
    ) -> None:
        """Log warnings if consecutive candle timestamps are non-sequential."""
        tf_minutes = {
            "M1": 1, "M5": 5, "M15": 15, "M30": 30,
            "H1": 60, "H4": 240, "D1": 1440,
        }.get(timeframe_label, 0)

        if tf_minutes == 0 or len(candles) < 2:
            return

        from datetime import timedelta
        expected_delta = timedelta(minutes=tf_minutes)
        threshold = expected_delta * 2  # allow up to one missing candle

        for i in range(1, len(candles)):
            t1 = datetime.fromisoformat(candles[i - 1].time)
            t2 = datetime.fromisoformat(candles[i].time)
            gap = t2 - t1
            if gap > threshold:
                logger.warning(
                    "Data gap detected on %s %s: %s → %s (gap: %s)",
                    timeframe_label,
                    candles[i - 1].time,
                    candles[i - 1].time,
                    candles[i].time,
                    gap,
                )

    # ---------------------------------------------------------
    # ACCOUNT INFO
    # ---------------------------------------------------------

    def account_info(self) -> dict:
        """Return current account info as a plain dict."""
        if not self.is_connected():
            raise RuntimeError("MT5 is not connected.")
        info = mt5.account_info()
        if info is None:
            raise RuntimeError("Could not retrieve account info.")
        return info._asdict()

    def symbol_info(self, symbol: str) -> dict:
        """Return symbol trading specs as a plain dict."""
        if not self.is_connected():
            raise RuntimeError("MT5 is not connected.")
        info = mt5.symbol_info(symbol)
        if info is None:
            raise RuntimeError(f"Symbol '{symbol}' info unavailable.")
        return info._asdict()
