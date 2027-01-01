"""The Musings page's script and default filters, run in Node against a stand-in page."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

_ROOT: Path = Path(__file__).resolve().parent.parent
_SCRIPT: Path = _ROOT / "web" / "static" / "musings.js"
_TEMPLATE: Path = _ROOT / "web" / "templates" / "musings.html"
# Just enough of a browser for the script: it prints the titles it lists, in order.
_HARNESS: str = """
const [script, defaults, changes, topics, report] = JSON.parse(require("fs").readFileSync(0, "utf8"));
const nodes = {};
function node() {
  return { value: "", children: [], listeners: {}, className: "", textContent: "",
    append(...c) { this.children.push(...c); }, replaceChildren(...c) { this.children = c; },
    add(c) { this.children.push(c); }, addEventListener(n, f) { this.listeners[n] = f; },
    setAttribute() {} };
}
global.document = { createElement: node,
  getElementById(id) { return nodes[id] || (nodes[id] = Object.assign(node(), { value: defaults[id] || "" })); } };
global.Option = function () {};
global.fetch = () => Promise.resolve({ json: () => ({ topics }) });
eval(require("fs").readFileSync(script, "utf8"));
setImmediate(() => {
  for (const [id, value] of Object.entries(changes)) {
    nodes[id][typeof value === "boolean" ? "checked" : "value"] = value;
    nodes[id].listeners.input();
  }
  const headings = nodes["mu-topics"].children.filter((c) => c.children.length).map((c) => c.children[0].children);
  const titles = headings.map((h) => h.find((x) => typeof x === "string" && x !== " "));
  const badged = titles.filter((_, i) => headings[i].some((x) => x.textContent === "In progress"));
  const reports = { titles, badged, disabled: Boolean(nodes["mu-hide-progress"].disabled) };
  console.log(JSON.stringify(reports[report]));
});
"""


def _topic(
    number: int, title: str, priority: str, space: str = "personal", completed: str = "", updated: int = 0,
    started: str = "",
) -> dict:
    """A topic as ``/api/musings`` returns it."""
    return {
        "id": number, "title": title, "priority": priority, "space": space, "completed": completed, "started": started,
        "category": "", "tags": [], "abstract": "", "entries": [], "prompt": "",
        "created": f"2026-11-{number:02d}", "updated": f"2026-12-{updated or number:02d}",
    }


# Newest first, as the server sends them.
_TOPICS: list[dict] = [
    _topic(9, "robot", "urgent", space="robotics"),
    _topic(8, "work", "urgent", space="work"),
    _topic(7, "done", "urgent", completed="2026-12-30", started="2026-12-29"),
    _topic(6, "none", "none"),
    _topic(5, "low", "low"),
    _topic(4, "high new", "high"),
    _topic(3, "medium", "medium", started="2026-12-31"),
    _topic(2, "high old", "high", updated=9),
    _topic(1, "urgent", "urgent"),
]


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class MusingsViewTest(unittest.TestCase):
    """What the page lists, and in what order."""

    def _listed(self, changes: dict[str, str | bool], report: str = "titles") -> list[str] | bool:
        """The titles shown after *changes* to the controls, starting from the template's defaults."""
        defaults: dict[str, str] = {}
        html: str = _TEMPLATE.read_text(encoding="utf-8")
        for name, body in re.findall(r'<select id="([\w-]+)"[^>]*>(.*?)</select>', html, re.DOTALL):
            chosen: re.Match | None = re.search(r'value="([^"]*)" selected', body)
            defaults[name] = chosen.group(1) if chosen else ""
        done: subprocess.CompletedProcess = subprocess.run(
            ["node", "-e", _HARNESS], input=json.dumps([str(_SCRIPT), defaults, changes, _TOPICS, report]),
            capture_output=True, text=True, check=True, timeout=30,
        )
        return json.loads(done.stdout)

    def test_opens_on_open_personal_musings_by_priority(self) -> None:
        self.assertEqual(["urgent", "high old", "high new", "medium", "low", "none"], self._listed({}))

    def test_the_filters_can_still_be_changed(self) -> None:
        self.assertEqual(["work"], self._listed({"mu-space": "work"}))
        self.assertEqual(["robot"], self._listed({"mu-space": "robotics"}))

    def test_lists_just_what_is_in_progress(self) -> None:
        self.assertEqual(["medium"], self._listed({"mu-status": "progress"}))
        self.assertEqual(["done"], self._listed({"mu-status": "done"}))

    def test_badges_only_what_is_in_progress(self) -> None:
        self.assertEqual(["medium"], self._listed({"mu-status": ""}, "badged"))

    def test_can_hide_what_is_in_progress(self) -> None:
        open_only: list[str] = ["urgent", "high old", "high new", "low", "none"]
        self.assertEqual(open_only, self._listed({"mu-hide-progress": True}))
        self.assertEqual(
            ["urgent", "done", *open_only[1:]], self._listed({"mu-status": "", "mu-hide-progress": True}),
        )

    def test_hiding_is_off_limits_when_nothing_open_is_listed(self) -> None:
        status: str
        disabled: bool
        for status, disabled in (("open", False), ("", False), ("progress", True), ("done", True)):
            with self.subTest(status=status):
                self.assertIs(disabled, self._listed({"mu-status": status}, "disabled"))
        # A box ticked earlier must not empty the in progress list.
        self.assertEqual(["medium"], self._listed({"mu-hide-progress": True, "mu-status": "progress"}))

    def test_a_number_search_ignores_the_dropdowns(self) -> None:
        self.assertEqual(["work"], self._listed({"mu-search": "#8"}))
        self.assertEqual(["done"], self._listed({"mu-search": "#7"}))

    def test_sorts_by_the_chosen_order(self) -> None:
        for order, expected in (
            ("newest", ["none", "low", "high new", "medium", "high old", "urgent"]),
            ("oldest", ["urgent", "medium", "high new", "low", "none", "high old"]),
            ("number", ["urgent", "high old", "medium", "high new", "low", "none"]),
            ("title", ["high new", "high old", "low", "medium", "none", "urgent"]),
        ):
            with self.subTest(order=order):
                self.assertEqual(expected, self._listed({"mu-sort": order}))


if __name__ == "__main__":
    unittest.main()
