"""Tests for the Nodes page filter (_matchesNodeFilter in web/static/app.js), run under Node.

A node's hardware model or role can arrive as a plain number when the radio
library has no name for it. The filter once called toLowerCase() on it and
threw, which stopped every search. Skipped when Node.js is not installed.

Run from the repo root:  .venv/bin/python -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import unittest

_REPO: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_APP_JS: str = os.path.join(_REPO, "web", "static", "app.js")
_NODE: str | None = shutil.which("node")

# Loads app.js into a sandbox (with a stub document) and, for each [node, filter]
# pair read from stdin, prints _matchesNodeFilter(node, filter), or "error: ..." if it threw.
_HARNESS: str = """
const fs = require("fs");
const vm = require("vm");
const ctx = { document: { addEventListener: () => {} }, String, JSON, console };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[process.argv.length - 1], "utf8") + "\\nthis._matchesNodeFilter = _matchesNodeFilter;", ctx);
const cases = JSON.parse(fs.readFileSync(0, "utf8"));
console.log(JSON.stringify(cases.map(([node, filter]) => {
  try { return ctx._matchesNodeFilter(node, filter); } catch (e) { return "error: " + e.message; }
})));
"""

_ONX2: dict = {"node_id": "!89eac666", "long_name": "Onyx Base", "short_name": "ONX2", "hardware_model": "RAK4631", "role": "CLIENT_BASE"}
_UNNAMED: dict = {"node_id": "!04f4954c", "long_name": "New Gadget", "short_name": "NG1", "hardware_model": 129, "role": 12}


@unittest.skipIf(_NODE is None, "Node.js is not installed")
class NodeFilterTests(unittest.TestCase):
    """_matchesNodeFilter() for names, devices, and fields that are numbers."""

    def _run(self, *cases: tuple[dict, str]) -> list[object]:
        """Runs _matchesNodeFilter() for each (node, lower-case filter) pair under Node."""
        proc: subprocess.CompletedProcess[str] = subprocess.run(
            [str(_NODE), "-e", _HARNESS, _APP_JS],
            input=json.dumps([list(c) for c in cases]),
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        result: list[object] = json.loads(proc.stdout)
        return result

    def test_short_and_long_name(self) -> None:
        """A node is found by its short name or part of its long name."""
        self.assertEqual(self._run((_ONX2, "onx2"), (_ONX2, "onyx"), (_ONX2, "zzz")), [True, True, False])

    def test_device(self) -> None:
        """A node is found by its hardware model."""
        self.assertEqual(self._run((_ONX2, "rak")), [True])

    def test_numeric_fields_do_not_throw(self) -> None:
        """A numeric hardware model or role never throws, and the number itself matches."""
        self.assertEqual(self._run((_UNNAMED, "onx2"), (_UNNAMED, "129"), (_UNNAMED, "ng1")), [False, True, True])

    def test_missing_fields(self) -> None:
        """Missing or null fields are treated as empty."""
        self.assertEqual(self._run(({"node_id": "!1", "hardware_model": None}, "x"), ({"node_id": "!2"}, "")), [False, True])


if __name__ == "__main__":
    unittest.main()
