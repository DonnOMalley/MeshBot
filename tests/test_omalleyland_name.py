"""The name O'MalleyLand is always written as one word."""
from __future__ import annotations

import os
import re
import subprocess
import unittest

ROOT: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# An apostrophe (plain, curly, escaped or an HTML entity) or none, then a gap before "Land".
SPACED: re.Pattern[str] = re.compile(r"\bO(?:\\?'|’|&#39;|&apos;|&rsquo;)?Malley(?:\s|&nbsp;)+Land", re.IGNORECASE)


class OMalleyLandNameTests(unittest.TestCase):
    def test_never_written_as_two_words(self) -> None:
        listed: str = subprocess.run(
            ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, check=True,
        ).stdout
        found: list[str] = []
        for name in filter(None, listed.split("\0")):
            try:
                with open(os.path.join(ROOT, name), encoding="utf-8") as file:
                    text: str = file.read()
            except (OSError, UnicodeDecodeError):
                continue
            if SPACED.search(text):
                found.append(name)
        self.assertEqual(found, [])
