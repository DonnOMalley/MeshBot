"""Time-based six-digit codes for the hidden MFA page (RFC 6238 TOTP)."""
from __future__ import annotations

import hashlib
import hmac
import struct

from common.constants import _MFA_CODE_DIGITS, _MFA_CODE_PERIOD_SECONDS, _MFA_SECRET_PURPOSE

# RFC 4226 dynamic truncation internals.
_COUNTER_FORMAT: str = ">Q"
_TRUNCATED_FORMAT: str = ">I"
_TRUNCATED_BYTES: int = 4
_OFFSET_MASK: int = 0x0F
_SIGN_BIT_MASK: int = 0x7FFFFFFF
_DECIMAL_BASE: int = 10
_TEXT_ENCODING: str = "utf-8"


class MfaCode:
    """Builds RFC 6238 time-based codes from a word the visitor enters.

    Each word is turned into its own secret (a SHA-256 ID), so everyone who
    enters the same word sees the same code at the same time, and different
    words give unrelated codes. Codes have ``_MFA_CODE_DIGITS`` digits and change
    every ``_MFA_CODE_PERIOD_SECONDS`` seconds, on the minute.
    """

    # region Public Functions
    @staticmethod
    def secret_for(word: str) -> bytes:
        """The secret (unique ID) for *word*.

        The word is used exactly as typed: case, spaces and punctuation all
        count, so ``Apple`` and ``apple`` give different codes.

        Args:
            word: The word the visitor entered.

        Returns:
            A 32-byte SHA-256 digest of the word.
        """
        secret: bytes = hashlib.sha256((_MFA_SECRET_PURPOSE + word).encode(_TEXT_ENCODING)).digest()
        return secret

    @staticmethod
    def code_at(secret: bytes, timestamp: float) -> str:
        """The code for *secret* in the period that contains *timestamp*.

        Args:
            secret: The HMAC-SHA1 key, normally from ``secret_for``.
            timestamp: Unix time in seconds.

        Returns:
            The code as a zero-padded string of ``_MFA_CODE_DIGITS`` digits.
        """
        counter: int = int(timestamp // _MFA_CODE_PERIOD_SECONDS)
        digest: bytes = hmac.new(secret, struct.pack(_COUNTER_FORMAT, counter), hashlib.sha1).digest()
        offset: int = digest[-1] & _OFFSET_MASK
        truncated: int = struct.unpack(_TRUNCATED_FORMAT, digest[offset:offset + _TRUNCATED_BYTES])[0] & _SIGN_BIT_MASK
        code: str = str(truncated % (_DECIMAL_BASE ** _MFA_CODE_DIGITS)).zfill(_MFA_CODE_DIGITS)
        return code

    @staticmethod
    def seconds_left(timestamp: float) -> float:
        """Seconds until the code for *timestamp* is replaced by the next one.

        Args:
            timestamp: Unix time in seconds.

        Returns:
            A value in ``(0, _MFA_CODE_PERIOD_SECONDS]``.
        """
        remaining: float = _MFA_CODE_PERIOD_SECONDS - (timestamp % _MFA_CODE_PERIOD_SECONDS)
        return remaining
    # endregion Public Functions
