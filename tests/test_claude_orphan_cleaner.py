"""Tests for the daily cleanup of sessions whose transcript is gone."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from web.claude_orphan_cleaner import ClaudeOrphanCleaner

GONE: str = "11111111-2222-3333-4444-555555555555"
KEPT: str = "99999999-2222-3333-4444-555555555555"
OLD: float = time.time() - 3 * 86400


class ClaudeOrphanCleanerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root: str = tempfile.mkdtemp()
        self.blocked: str = ""
        self.forgotten: list[str] = []
        self.cleaner = ClaudeOrphanCleaner(
            self._path("home"), lambda sid: self.blocked, self.forgotten.append, threading.Lock(),
            self._path("tmp"), self._path("cache"),
        )

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def _path(self, *parts: str) -> str:
        return os.path.join(self.root, *parts)

    def _write(self, path: str, *records: dict, mtime: float = OLD) -> str:
        full: str = self._path(path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r) + "\n" for r in records)
        folder: str = full
        while folder != self.root:
            os.utime(folder, (mtime, mtime))
            folder = os.path.dirname(folder)
        return full

    def _history(self, *session_ids: str, stamp: float = OLD) -> str:
        return self._write("home/history.jsonl", *[
            {"sessionId": sid, "display": "prompt " + sid, "timestamp": int(stamp * 1000)} for sid in session_ids
        ])

    def _read(self, path: str) -> str:
        with open(path, encoding="utf-8") as f:
            return f.read()

    def test_removes_only_sessions_without_a_transcript(self) -> None:
        transcript: str = self._write(f"home/projects/-p/{KEPT}.jsonl", {"sessionId": KEPT})
        history: str = self._history(GONE, KEPT)
        left: str = self._write(f"home/file-history/{GONE}/a@v1", {})
        kept: str = self._write(f"home/file-history/{KEPT}/a@v1", {})
        self.assertEqual(self.cleaner.clean(), 1)
        self.assertFalse(os.path.exists(left))
        self.assertTrue(os.path.exists(kept) and os.path.exists(transcript))
        self.assertNotIn(GONE, self._read(history))
        self.assertIn(KEPT, self._read(history))
        self.assertEqual(self.forgotten, [GONE])

    def test_finds_every_kind_of_trace(self) -> None:
        self._write(f"home/projects/-p/{KEPT}.jsonl", {})
        ids: list[str] = [f"{n}0000000-2222-3333-4444-555555555555" for n in range(6)]
        self._write(f"home/todos/{ids[0]}-agent.json", {})
        self._write(f"home/plans/{ids[1]}-drafts/plan.md", {})
        self._write(f"home/debug/{ids[2]}.txt", {})
        self._write(f"tmp/-p/{ids[3]}/out", {})
        self._write("home/jobs/aa/state.json", {"sessionId": ids[4]})
        self._write("cache/-p/mcp/1.jsonl", {"sessionId": ids[5]})
        self.assertEqual(self.cleaner.orphans(), ids)

    def test_recent_sessions_are_left(self) -> None:
        self._write(f"home/projects/-p/{KEPT}.jsonl", {})
        self._history(GONE, stamp=time.time())
        self.assertEqual(self.cleaner.clean(), 0)
        self._history(GONE)
        self._write(f"home/session-env/{GONE}/env", {}, mtime=time.time())
        self.assertEqual(self.cleaner.clean(), 0)

    def test_recently_written_trace_without_a_numeric_timestamp_is_left(self) -> None:
        self._write(f"home/projects/-p/{KEPT}.jsonl", {})
        log: str = self._write("cache/-p/mcp/1.jsonl", {"sessionId": GONE, "timestamp": "text"}, mtime=time.time())
        self.assertEqual(self.cleaner.orphans(), [])
        os.utime(log, (OLD, OLD))
        self.assertEqual(self.cleaner.orphans(), [GONE])
        for bad in (None, True, False, 0, -1, float("nan")):
            record: dict = {"sessionId": GONE} if bad is None else {"sessionId": GONE, "timestamp": bad}
            self._write("home/history.jsonl", record, mtime=time.time())
            self.assertEqual(self.cleaner.orphans(), [], f"timestamp {bad!r}")

    def test_stop_waits_for_a_clean_in_progress(self) -> None:
        started: threading.Event = threading.Event()
        done: list[bool] = []

        def slow_clean() -> int:
            started.set()
            time.sleep(0.2)
            done.append(True)
            return 0

        with patch("web.claude_orphan_cleaner._CLAUDE_CLEANUP_FIRST_DELAY_SECONDS", 0.0), \
                patch.object(self.cleaner, "clean", slow_clean):
            self.cleaner.start()
            self.assertTrue(started.wait(5))
            self.cleaner.stop()
        self.assertEqual(done, [True])

    def test_session_used_after_the_scan_is_left(self) -> None:
        self._write(f"home/projects/-p/{KEPT}.jsonl", {})
        self._history(GONE)
        test: ClaudeOrphanCleanerTests = self

        class TouchingLock:
            def __enter__(self) -> None:
                test._history(GONE, stamp=time.time())

            def __exit__(self, *args: object) -> None:
                pass

        self.cleaner.use_lock(TouchingLock())
        self.assertEqual(self.cleaner.clean(), 0)
        self.assertIn(GONE, self._read(self._path("home/history.jsonl")))

    def test_session_with_only_a_subagent_transcript_is_left(self) -> None:
        self._write(f"home/projects/-p/{KEPT}.jsonl", {})
        agent: str = self._write(f"home/projects/-p/{GONE}/subagents/agent-1.jsonl", {"sessionId": GONE})
        self._history(GONE)
        self.assertEqual(self.cleaner.clean(), 0)
        self.assertTrue(os.path.exists(agent))

    def test_running_sessions_are_left(self) -> None:
        self._write(f"home/projects/-p/{KEPT}.jsonl", {})
        history: str = self._history(GONE)
        self.blocked = "running"
        self.assertEqual(self.cleaner.clean(), 0)
        self.assertIn(GONE, self._read(history))

    def test_nothing_is_removed_when_no_transcript_is_found(self) -> None:
        history: str = self._history(GONE)
        self.assertEqual(self.cleaner.clean(), 0)
        self.assertIn(GONE, self._read(history))
        self._write("home/projects/-p/notes.jsonl", {})
        self.assertEqual(self.cleaner.clean(), 0, "a file that is not a session is no transcript")
        self.assertIn(GONE, self._read(history))


if __name__ == "__main__":
    unittest.main()
