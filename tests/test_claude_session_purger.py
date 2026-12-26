"""Tests for permanently deleting a Claude Code session."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest

from web.claude_session_purger import ClaudeSessionPurger

SID: str = "11111111-2222-3333-4444-555555555555"
OTHER: str = "99999999-2222-3333-4444-555555555555"


class ClaudeSessionPurgerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root: str = tempfile.mkdtemp()
        self.purger = ClaudeSessionPurger(self._path("home"), self._path("tmp"), self._path("cache"))

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def _path(self, *parts: str) -> str:
        return os.path.join(self.root, *parts)

    def _write(self, path: str, *records: object) -> str:
        full: str = self._path(path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.writelines((r if isinstance(r, str) else json.dumps(r)) + "\n" for r in records)
        return full

    def _read(self, path: str) -> str:
        with open(path, encoding="utf-8") as f:
            return f.read()

    def _session_files(self, sid: str, job: str) -> list[str]:
        return [self._write(p, {"sessionId": sid}) for p in (
            f"home/projects/-p/{sid}.jsonl", f"home/projects/-p/{sid}/subagents/a.jsonl",
            f"home/file-history/{sid}/abc@v1", f"home/session-env/{sid}/env",
            f"home/plans/{sid}-drafts/plan.md", f"home/jobs/{job}/state.json",
            f"tmp/-p/{sid}/tasks/out",
        )]

    def test_removes_only_that_session(self) -> None:
        gone: list[str] = self._session_files(SID, "aa")
        kept: list[str] = self._session_files(OTHER, "bb")
        note: str = self._write("home/projects/-p/memory/note.md", f"originSessionId: {SID}")
        self.assertGreater(self.purger.purge(SID), 0)
        self.assertEqual([p for p in gone if os.path.exists(p)], [])
        self.assertEqual([p for p in kept + [note] if not os.path.exists(p)], [])

    def test_prompts_pastes_and_logs(self) -> None:
        history: str = self._write(
            "home/history.jsonl",
            {"sessionId": SID, "display": "secret", "pastedContents": {
                "1": {"contentHash": "only"}, "2": {"contentHash": "shared"}}},
            {"sessionId": OTHER, "display": "keep only", "pastedContents": {"1": {"contentHash": "shared"}}},
            "not json",
        )
        only: str = self._write("home/paste-cache/only.txt", "x")
        shared: str = self._write("home/paste-cache/shared.txt", "y")
        log: str = self._write("cache/-p/mcp/1.jsonl", {"sessionId": SID}, {"sessionId": OTHER})
        alone: str = self._write("cache/-p/mcp/2.jsonl", {"sessionId": SID})
        self.purger.purge(SID)
        self.assertNotIn("secret", self._read(history))
        self.assertIn("keep", self._read(history))
        self.assertIn("not json", self._read(history))
        self.assertNotIn(SID, self._read(log))
        self.assertEqual([os.path.exists(p) for p in (only, shared, alone)], [False, True, False])


if __name__ == "__main__":
    unittest.main()
