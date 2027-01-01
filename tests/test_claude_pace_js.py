"""Tests for the plan usage pace helpers in web/static/claude.js, run under Node.

_clPacePercent() says how much of a limit's window has passed, and _clPaceText()
words the gap between that and the percent used. Skipped when Node.js is not
installed.

Run from the repo root:  .venv/bin/python -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import unittest

_REPO: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_CLAUDE_JS: str = os.path.join(_REPO, "web", "static", "claude.js")
_NODE: str | None = shutil.which("node")

# Loads claude.js into a sandbox (with a stub document and a fixed clock) and
# prints the result of each [function, arguments] call read from stdin.
_HARNESS: str = """
const fs = require("fs");
const vm = require("vm");
const ctx = { document: { addEventListener: () => {} } };
vm.createContext(ctx);
vm.runInContext('Date.now = () => Date.parse("2026-01-10T00:00:00Z");', ctx);
vm.runInContext(fs.readFileSync(process.argv[process.argv.length - 1], "utf8"), ctx);
const calls = JSON.parse(fs.readFileSync(0, "utf8"));
console.log(JSON.stringify(calls.map(([name, args]) => ctx[name](...args))));
"""

_HOUR_MS: int = 3_600_000
_SESSION_MS: int = 5 * _HOUR_MS


@unittest.skipIf(_NODE is None, "Node.js is not installed")
class ClaudePaceTests(unittest.TestCase):
    """Where even use would be by now, and how the page words it."""

    # region Protected Functions
    def _run(self, *calls: tuple[str, list]) -> list:
        """Runs each (function name, arguments) call under Node."""
        proc: subprocess.CompletedProcess[str] = subprocess.run(
            [str(_NODE), "-e", _HARNESS, _CLAUDE_JS],
            input=json.dumps(calls),
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        result: list = json.loads(proc.stdout)
        return result
    # endregion Protected Functions

    # region Public Functions
    def test_pace_is_the_share_of_the_window_gone(self) -> None:
        """Half an hour into a 5 hour window is 10%."""
        out: list = self._run(("_clPacePercent", ["2026-01-10T04:30:00Z", _SESSION_MS]))
        self.assertAlmostEqual(out[0], 10.0)

    def test_pace_stays_between_0_and_100(self) -> None:
        """A past reset reads 100, and a reset more than a window away reads 0."""
        out: list = self._run(
            ("_clPacePercent", ["2026-01-09T23:00:00Z", _SESSION_MS]),
            ("_clPacePercent", ["2026-01-10T06:00:00Z", _SESSION_MS]),
        )
        self.assertEqual(out, [100, 0])

    def test_no_pace_without_a_reset_time(self) -> None:
        """A missing or unreadable reset time gives no pace."""
        out: list = self._run(("_clPacePercent", [None, _SESSION_MS]), ("_clPacePercent", ["soon", _SESSION_MS]))
        self.assertEqual(out, [None, None])

    def test_wording(self) -> None:
        """Over, under and on pace, with one point in the singular."""
        out: list = self._run(
            ("_clPaceText", [62, 10]),
            ("_clPaceText", [30, 71]),
            ("_clPaceText", [11, 10]),
            ("_clPaceText", [40, 40]),
        )
        self.assertEqual(
            out,
            [
                "On pace: 10% · 52 points over",
                "On pace: 71% · 41 points under",
                "On pace: 10% · 1 point over",
                "On pace: 40% · right on it",
            ],
        )
    # endregion Public Functions


if __name__ == "__main__":
    unittest.main()
