"""Tests for refusing to delete a session that may be running."""
from __future__ import annotations

import os
import shutil
import tempfile
import time
import unittest

from web.claude_session_guard import ClaudeSessionGuard

SID: str = "11111111-2222-3333-4444-555555555555"
HOUR: float = 3600.0


class ClaudeSessionGuardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root: str = tempfile.mkdtemp()
        self.guard = ClaudeSessionGuard(self._path("home"), self._path("tmp"), self._path("proc"))

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def _path(self, *parts: str) -> str:
        return os.path.join(self.root, *parts)

    def _write(self, path: str, text: str = "{}", age: float = HOUR) -> str:
        full: str = self._path(path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)
        then: float = time.time() - age
        os.utime(full, (then, then))
        folder: str = os.path.dirname(full)
        while folder != self.root:  # a new file also touches its folders
            os.utime(folder, (time.time() - HOUR, time.time() - HOUR))
            folder = os.path.dirname(folder)
        return full

    def test_quiet_session_can_be_deleted(self) -> None:
        self._write(f"home/projects/-p/{SID}.jsonl")
        self.assertEqual(self.guard.blocked_reason(SID), "")

    def test_any_recent_file_blocks(self) -> None:
        for path in (f"home/projects/-p/{SID}.jsonl", f"home/projects/-p/{SID}/subagents/a.jsonl",
                     f"tmp/-p/{SID}/tasks/out"):
            full: str = self._write(path, age=60)
            self.assertIn("in 14 min", self.guard.blocked_reason(SID), path)
            os.remove(full)
            self._write(path)

    def test_recent_job_record_blocks(self) -> None:
        self._write(f"home/projects/-p/{SID}.jsonl")
        self._write("home/jobs/aa/state.json", f'{{"sessionId": "{SID}"}}', age=60)
        self.assertIn("active recently", self.guard.blocked_reason(SID))

    def test_process_naming_the_session_blocks_however_old(self) -> None:
        self._write(f"home/projects/-p/{SID}.jsonl")
        self._write("proc/123/cmdline", f"claude\0--resume={SID}\0")
        self.assertIn("still running", self.guard.blocked_reason(SID))

    def test_status_file_blocks_however_old(self) -> None:
        self._write(f"home/projects/-p/{SID}.jsonl")
        self._write("home/sessions/1.json", f'{{"pid": {os.getpid()}, "sessionId": "{SID}"}}')
        self.assertIn("still running", self.guard.blocked_reason(SID))


if __name__ == "__main__":
    unittest.main()
