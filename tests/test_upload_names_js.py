"""Tests for the naming helpers in web/static/upload_names.js, run under Node.

Skipped when Node.js is not installed.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import unittest

_REPO: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_NAMES_JS: str = os.path.join(_REPO, "web", "static", "upload_names.js")
_NODE: str | None = shutil.which("node")
_HARNESS: str = """
const fs = require("fs");
const vm = require("vm");
const ctx = { TextEncoder, document: {addEventListener() {}} };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
console.log(JSON.stringify({
  untouched: ctx.flTypedName("trip.final", "trip.final.JPG"),
  renamed: ctx.flTypedName("  beach ", "IMG_1.jpg"),
  retyped: ctx.flTypedName("beach.JPG", "IMG_1.jpg"),
  noExtension: ctx.flTypedName("notes", "README"),
  empty: ctx.flTypedName("   ", "a.txt"),
  errors: ["", "..", "a/b.txt", "end.", "x".repeat(256), "fine (2).pdf"].map((n) => !!ctx.flNameError(n)),
  folders: ["", "Trip/Day 1/", "Trip/Bad:Name/", "end./"].map((p) => !!ctx.flPrefixError(p)),
  camera: ctx.flPhotoName("image.jpeg", new Date(2026, 0, 5, 9, 7, 3)),
  bare: ctx.flPhotoName("image", new Date(2026, 0, 5, 9, 7, 3)),
}));
"""


@unittest.skipUnless(_NODE, "Node.js is not installed")
class UploadNameTests(unittest.TestCase):
    def test_names(self) -> None:
        run = subprocess.run([str(_NODE), "-e", _HARNESS, _NAMES_JS], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(run.stdout), {
            "untouched": "trip.final.JPG",
            "renamed": "beach.jpg",
            "retyped": "beach.jpg",
            "noExtension": "notes",
            "empty": "",
            "errors": [True, True, True, True, True, False],
            "folders": [False, False, True, True],
            "camera": "Photo 2026-01-05 090703.jpeg",
            "bare": "Photo 2026-01-05 090703.jpg",
        })


if __name__ == "__main__":
    unittest.main()
