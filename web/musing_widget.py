"""The text the O'MalleyLand Musings dashboard widget shows."""
from __future__ import annotations

from common.constants import (
    _MUSING_WIDGET_EMPTY,
    _MUSING_WIDGET_LEGEND,
    _MUSING_WIDGET_LINES,
    _MUSING_WIDGET_STARTED,
    _MUSING_WIDGET_SYMBOLS,
    _MUSING_WIDGET_TITLE,
    _MUSINGS_PRIORITIES,
    _WIDGET_CARD_CHARS,
    _WIDGET_EXPANDED_CHARS,
    _WIDGET_MAX_BYTES,
)
from web.widget_text import WidgetText


class MusingWidget(WidgetText):
    """Lays out the open musings of every side, the most urgent first."""

    # region Public Functions
    def view(self, topics: list[dict]) -> dict[str, str]:
        """The title and the text for both sizes of the widget.

        Args:
            topics: Every musing, completed or not.

        Returns:
            ``title``, ``card`` and ``expanded``; a symbol before each musing
            gives its side, and the last line says which is which.
        """
        ordered: list[dict] = sorted(
            (t for t in topics if not t["completed"]),
            key=lambda t: (_MUSINGS_PRIORITIES.index(t["priority"]), t["created"]),
        )
        shown: list[dict] = ordered[:_MUSING_WIDGET_LINES]
        count: str = str(len(ordered)) if len(shown) == len(ordered) else f"{len(shown)} of {len(ordered)}"
        return {
            "title": f"{_MUSING_WIDGET_TITLE} ({count})",
            "card": self._lines(shown, _WIDGET_CARD_CHARS),
            "expanded": self._lines(shown, _WIDGET_EXPANDED_CHARS),
        }
    # endregion Public Functions

    # region Protected Functions
    def _lines(self, topics: list[dict], width: int) -> str:
        """One musing to a line, then the key to the symbols."""
        # Each line's share of the size limit, so a long one can't push the key off the end.
        room: int = (_WIDGET_MAX_BYTES - len(_MUSING_WIDGET_LEGEND.encode("utf-8"))) // _MUSING_WIDGET_LINES - 1
        lines: list[str] = [
            self._line(self._described(t), width).encode("utf-8")[:room].decode("utf-8", errors="ignore")
            for t in topics
        ]
        return self._fitted([*(lines or [_MUSING_WIDGET_EMPTY]), _MUSING_WIDGET_LEGEND])

    def _described(self, topic: dict) -> str:
        """A musing's side symbol, in-progress mark, priority initial and title."""
        priority: str = topic["priority"]
        mark: str = "" if priority == _MUSINGS_PRIORITIES[-1] else f"[{priority[0].upper()}] "
        title: str = " ".join(topic["title"].split())
        started: str = _MUSING_WIDGET_STARTED if topic["started"] else ""
        return f"{_MUSING_WIDGET_SYMBOLS[topic['space']]} {started}{mark}{title}"
    # endregion Protected Functions
