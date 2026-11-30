"""Tests for MfaSessions: passkeys kept on the server only while a session is active."""
from __future__ import annotations

import unittest

from web.web_server import WebServer  # noqa: F401  (first: it reloads web.mfa_sessions on import)
from web.mfa_sessions import MfaSessions

PASSKEY_ID: bytes = b"\x01" * 32
OTHER_ID: bytes = b"\x02" * 32
IDLE: float = 90.0


class MfaSessionsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now: float = 1000.0
        self.sessions: MfaSessions = MfaSessions(idle_seconds=IDLE, clock=lambda: self.now)

    def test_join_creates_passkey_and_touch_returns_it(self) -> None:
        token: str = self.sessions.join(PASSKEY_ID)
        self.assertEqual(self.sessions.passkey_count, 1)
        self.assertEqual(self.sessions.touch(token), PASSKEY_ID)
        self.assertIsNone(self.sessions.touch("unknown"))

    def test_tokens_are_unique(self) -> None:
        self.assertNotEqual(self.sessions.join(PASSKEY_ID), self.sessions.join(PASSKEY_ID))
        self.assertEqual((self.sessions.passkey_count, self.sessions.session_count), (1, 2))

    def test_passkey_deleted_when_last_session_leaves(self) -> None:
        first: str = self.sessions.join(PASSKEY_ID)
        second: str = self.sessions.join(PASSKEY_ID)
        self.sessions.leave(first)
        self.assertEqual(self.sessions.passkey_count, 1)
        self.sessions.leave(second)
        self.assertEqual((self.sessions.passkey_count, self.sessions.session_count), (0, 0))
        self.sessions.leave(second)  # leaving twice is harmless
        third: str = self.sessions.join(PASSKEY_ID)
        self.assertEqual(self.sessions.touch(third), PASSKEY_ID)

    def test_idle_sessions_dropped_active_ones_kept(self) -> None:
        idle: str = self.sessions.join(PASSKEY_ID)
        active: str = self.sessions.join(OTHER_ID)
        self.now += IDLE - 1
        self.assertEqual(self.sessions.touch(active), OTHER_ID)
        self.now += 2
        self.assertIsNone(self.sessions.touch(idle))
        self.assertEqual(self.sessions.touch(active), OTHER_ID)
        self.assertEqual((self.sessions.passkey_count, self.sessions.session_count), (1, 1))
        self.now += IDLE + 1
        self.assertEqual((self.sessions.passkey_count, self.sessions.session_count), (0, 0))

    def test_snapshot_and_restore(self) -> None:
        token: str = self.sessions.join(PASSKEY_ID)
        copy: MfaSessions = MfaSessions(idle_seconds=IDLE, clock=lambda: self.now)
        copy.restore(self.sessions.snapshot())
        self.assertEqual(copy.touch(token), PASSKEY_ID)
        self.now += IDLE + 1
        copy.restore({"stale": (OTHER_ID.hex(), 0.0)})
        self.assertEqual((copy.passkey_count, copy.session_count), (0, 0))


if __name__ == "__main__":
    unittest.main()
