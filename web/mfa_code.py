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
    """Builds RFC 6238 time-based codes from a passkey the visitor enters.

    Each passkey is turned into its own ID with HMAC-SHA256 keyed by the bot's
    ``MfaSecret``. Everyone who enters the same passkey on this bot sees the same
    code at the same time; different passkeys, or the same passkey on a bot with
    a different ``MfaSecret``, give unrelated codes. Because the server secret is
    needed to work out a code, short passkeys can't be cracked offline from a
    code someone has seen. Codes have ``_MFA_CODE_DIGITS`` digits and change
    every ``_MFA_CODE_PERIOD_SECONDS`` seconds, on the minute.
    """

    # region Public Functions
    @staticmethod
    def secret_for(server_secret: str, passkey: str) -> bytes:
        """The secret (unique ID) for *passkey* on a bot whose secret is *server_secret*.

        The passkey is used exactly as typed: case, spaces and punctuation all
        count, so ``Apple`` and ``apple`` give different codes.

        Args:
            server_secret: The ``MfaSecret`` value from the config file.
            passkey: The passkey the visitor entered.

        Returns:
            A 32-byte HMAC-SHA256 digest of the passkey.
        """
        secret: bytes = hmac.new(
            server_secret.encode(_TEXT_ENCODING), (_MFA_SECRET_PURPOSE + passkey).encode(_TEXT_ENCODING), hashlib.sha256
        ).digest()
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
