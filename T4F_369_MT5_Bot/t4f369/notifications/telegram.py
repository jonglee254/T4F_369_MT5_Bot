"""
T4F x 369 — Telegram Notification Service

Sends structured alerts for every significant strategy event.

A BUY or SELL alert is NEVER sent before all 8 strategy stages
have been completed and confirmed.

Supported events:
  bot_started, mt5_connected, mt5_disconnected,
  protected_swing_detected, numerical_level_projected,
  m15_breakout_detected, bsl_sweep_detected, ssl_sweep_detected,
  m1_reversal_confirmed, fvg_detected, midpoint_retest,
  setup_invalidated, confirmed_signal,
  order_submitted, order_rejected, position_closed,
  daily_risk_limit, emergency_shutdown.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Optional

logger = logging.getLogger(__name__)

try:
    import requests
    _REQUESTS_OK = True
except ImportError:
    _REQUESTS_OK = False


class TelegramNotifier:
    """
    Send Telegram messages via the Bot API.

    Args:
        token   : Telegram bot token from BotFather.
        chat_id : Target chat/group/channel ID.
        enabled : Global on/off switch.
    """

    _BASE_URL = "https://api.telegram.org/bot{token}/sendMessage"

    def __init__(
        self,
        token: str,
        chat_id: str,
        enabled: bool = True,
    ) -> None:
        self.token   = token
        self.chat_id = chat_id
        self.enabled = enabled and bool(token) and bool(chat_id)

    def _send(self, text: str) -> None:
        if not self.enabled:
            return

        if not _REQUESTS_OK:
            logger.warning("requests not installed — Telegram disabled.")
            return

        url = self._BASE_URL.format(token=self.token)
        payload = {
            "chat_id": self.chat_id,
            "text": text,
            "parse_mode": "HTML",
        }

        try:
            resp = requests.post(url, json=payload, timeout=10)
            if not resp.ok:
                logger.warning("Telegram send failed: %s", resp.text)
        except Exception as exc:
            logger.error("Telegram error: %s", exc)

    # ---------------------------------------------------------
    # SYSTEM EVENTS
    # ---------------------------------------------------------

    def bot_started(self) -> None:
        self._send("🟢 <b>T4F x 369 Bot started.</b>")

    def mt5_connected(self, account_id: str, broker: str) -> None:
        self._send(
            f"🔗 MT5 connected\n"
            f"Account: <b>{account_id}</b>\n"
            f"Broker: {broker}"
        )

    def mt5_disconnected(self, account_id: str) -> None:
        self._send(
            f"⚠️ MT5 <b>disconnected</b>\n"
            f"Account: {account_id}\nAttempting reconnect…"
        )

    def emergency_shutdown(self, reason: str) -> None:
        self._send(
            f"🚨 <b>EMERGENCY SHUTDOWN</b>\nReason: {reason}"
        )

    def daily_risk_limit(self, account_id: str) -> None:
        self._send(
            f"⛔ Daily risk limit reached.\n"
            f"Account: {account_id}\nNo new positions."
        )

    # ---------------------------------------------------------
    # STRATEGY EVENTS
    # ---------------------------------------------------------

    def protected_swing(
        self,
        instrument: str,
        swing_type: str,
        price: Decimal,
        digital_root: int,
        step: int,
    ) -> None:
        self._send(
            f"📌 Protected swing detected\n"
            f"Instrument: <b>{instrument}</b>\n"
            f"Type: {swing_type.upper()}\n"
            f"Price: {price}\n"
            f"Digital root: {digital_root} → Step: {step}"
        )

    def bsl_sweep(
        self,
        instrument: str,
        swept_level: Decimal,
        wick: Decimal,
        close: Decimal,
        time: str,
    ) -> None:
        self._send(
            f"🔴 BSL Sweep detected\n"
            f"Instrument: <b>{instrument}</b>\n"
            f"Swept level: {swept_level}\n"
            f"Wick high: {wick}  Close: {close}\n"
            f"Time: {time}\n"
            f"⏳ Waiting for M1 bearish reversal…"
        )

    def ssl_sweep(
        self,
        instrument: str,
        swept_level: Decimal,
        wick: Decimal,
        close: Decimal,
        time: str,
    ) -> None:
        self._send(
            f"🟢 SSL Sweep detected\n"
            f"Instrument: <b>{instrument}</b>\n"
            f"Swept level: {swept_level}\n"
            f"Wick low: {wick}  Close: {close}\n"
            f"Time: {time}\n"
            f"⏳ Waiting for M1 bullish reversal…"
        )

    def m1_reversal(
        self,
        instrument: str,
        direction: str,
        time: str,
    ) -> None:
        emoji = "🔴" if direction == "bearish" else "🟢"
        self._send(
            f"{emoji} M1 {direction.upper()} reversal confirmed\n"
            f"Instrument: <b>{instrument}</b>\n"
            f"Time: {time}\n"
            f"🔍 Searching for first aligned FVG…"
        )

    def fvg_detected(
        self,
        instrument: str,
        direction: str,
        lower: Decimal,
        upper: Decimal,
        midpoint: Decimal,
        time: str,
    ) -> None:
        emoji = "🔴" if direction == "bearish" else "🟢"
        self._send(
            f"{emoji} FVG identified\n"
            f"Instrument: <b>{instrument}</b>\n"
            f"Direction: {direction.upper()}\n"
            f"Lower: {lower}  Upper: {upper}\n"
            f"<b>Midpoint (entry zone): {midpoint}</b>\n"
            f"Time: {time}\n"
            f"⏳ Waiting for 50% retracement…"
        )

    def confirmed_signal(
        self,
        instrument: str,
        direction: str,
        entry: Decimal,
        stop: Decimal,
        setup_id: str,
    ) -> None:
        emoji = "🔴 SELL" if direction == "bearish" else "🟢 BUY"
        self._send(
            f"✅ <b>CONFIRMED SIGNAL</b>\n"
            f"{emoji}\n"
            f"Instrument: <b>{instrument}</b>\n"
            f"Entry (midpoint): {entry}\n"
            f"Stop-loss: {stop}\n"
            f"Setup ID: {setup_id}\n"
            f"All 8 stages confirmed."
        )

    def setup_invalidated(
        self,
        instrument: str,
        reason: str,
        setup_id: str,
    ) -> None:
        self._send(
            f"❌ Setup invalidated\n"
            f"Instrument: <b>{instrument}</b>\n"
            f"Reason: {reason}\n"
            f"Setup ID: {setup_id}"
        )

    def order_submitted(
        self,
        instrument: str,
        direction: str,
        volume: Decimal,
        entry: Decimal,
        stop: Decimal,
        account_id: str,
    ) -> None:
        self._send(
            f"📤 Order submitted\n"
            f"Account: {account_id}\n"
            f"Instrument: <b>{instrument}</b>\n"
            f"Direction: {direction.upper()}\n"
            f"Volume: {volume}  Entry: {entry}  SL: {stop}"
        )

    def order_rejected(
        self,
        instrument: str,
        reason: str,
        account_id: str,
    ) -> None:
        self._send(
            f"⛔ Order rejected\n"
            f"Account: {account_id}\n"
            f"Instrument: <b>{instrument}</b>\n"
            f"Reason: {reason}"
        )

    def position_closed(
        self,
        instrument: str,
        pnl: Decimal,
        account_id: str,
    ) -> None:
        result = "PROFIT ✅" if pnl >= 0 else "LOSS ❌"
        self._send(
            f"📊 Position closed — {result}\n"
            f"Account: {account_id}\n"
            f"Instrument: <b>{instrument}</b>\n"
            f"P/L: {pnl:+.2f}"
        )
