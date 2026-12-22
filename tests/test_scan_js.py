"""Tests for web/static/scan.js (the in-browser multi-page PDF builder), run under Node.

Skipped when Node.js is not installed.
"""
from __future__ import annotations

import base64
import os
import re
import shutil
import subprocess
import unittest

_REPO: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SCAN_JS: str = os.path.join(_REPO, "web", "static", "scan.js")
_NODE: str | None = shutil.which("node")
_JPEG_B64: str = (
    "/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////"
    "wAALCAABAAEBAREA/8QAFAABAAAAAAAAAAAAAAAAAAAAA//EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAD8AKp//2Q=="
)
_HARNESS: str = """
const fs = require("fs");
const vm = require("vm");
const ctx = { TextEncoder, Blob, Uint8Array, Math, Number, String, Array, document: {addEventListener() {}} };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8") + "\\nthis.scanBuildPdf = scanBuildPdf; this.scanPdfFileName = scanPdfFileName;", ctx);
(async () => {
  const jpeg = new Uint8Array(Buffer.from(process.argv[3], "base64"));
  const pages = [{bytes: jpeg, width: 1000, height: 1400}, {bytes: jpeg, width: 1400, height: 1000}];
  const blob = ctx.scanBuildPdf(pages);
  fs.writeFileSync(process.argv[2], Buffer.from(await blob.arrayBuffer()));
  console.log(ctx.scanPdfFileName('  a/b: "c".PDF '));
})();
"""


@unittest.skipUnless(_NODE, "Node.js is not installed")
class ScanPdfTests(unittest.TestCase):
    def test_builds_a_valid_two_page_pdf(self) -> None:
        out: str = os.path.join(os.environ.get("TMPDIR", "/tmp"), "scan_test.pdf")
        run = subprocess.run([str(_NODE), "-e", _HARNESS, _SCAN_JS, out, _JPEG_B64], capture_output=True, text=True, check=True)
        self.assertEqual(run.stdout.strip(), 'a/b: "c".pdf')
        with open(out, "rb") as f:
            data: bytes = f.read()
        os.remove(out)
        self.assertTrue(data.startswith(b"%PDF-1.4"))
        self.assertTrue(data.rstrip().endswith(b"%%EOF"))
        self.assertEqual(len(re.findall(rb"/Type /Page /", data)), 2)
        # every xref offset must point at its "n 0 obj"
        start: int = int(re.search(rb"startxref\n(\d+)", data).group(1))
        entries = re.findall(rb"(\d{10}) 00000 n ", data[start:])
        for n, off in enumerate(entries, start=1):
            self.assertTrue(data[int(off):].startswith(f"{n} 0 obj".encode()))
        self.assertIn(base64.b64decode(_JPEG_B64), data)


if __name__ == "__main__":
    unittest.main()
