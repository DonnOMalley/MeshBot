"""Time-based six-digit codes for the hidden MFA page (RFC 6238 TOTP)."""
from __future__ import annotations

import hashlib
import hmac
import struct

from common.constants import _MFA_CODE_DIGITS, _MFA_CODE_PERIOD_SECONDS

# RFC 4226 dynamic truncation internals.
_COUNTER_FORMAT: str = ">Q"
_TRUNCATED_FORMAT: str = ">I"
_TRUNCATED_BYTES: int = 4
_OFFSET_MASK: int = 0x0F
_SIGN_BIT_MASK: int = 0x7FFFFFFF
_DECIMAL_BASE: int = 10
_PASSKEY_ENCODING: str = "utf-8"


class MfaCode:
    """Builds RFC 6238 time-based codes from a passkey.

    The passkey's UTF-8 bytes are the HMAC-SHA1 secret. Codes have
    ``_MFA_CODE_DIGITS`` digits and change every ``_MFA_CODE_PERIOD_SECONDS``
    seconds, on the minute, so every browser shows the same code at the same
    time, and any standard TOTP tool given the same secret and period agrees.
    """

    # region Public Functions
    @staticmethod
    def code_at(passkey: str, timestamp: float) -> str:
        """The code for the period that contains *timestamp*.

        Args:
            passkey: The ``MfaPasskey`` value from the config file.
            timestamp: Unix time in seconds.

        Returns:
            The code as a zero-padded string of ``_MFA_CODE_DIGITS`` digits.
        """
        counter: int = int(timestamp // _MFA_CODE_PERIOD_SECONDS)
        digest: bytes = hmac.new(
            passkey.encode(_PASSKEY_ENCODING), struct.pack(_COUNTER_FORMAT, counter), hashlib.sha1
        ).digest()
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
