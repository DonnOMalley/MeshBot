"""The text the O'MalleyLand To-Do dashboard widget shows."""
from __future__ import annotations

from common.constants import (
    _WIDGET_CARD_CHARS,
    _WIDGET_EMPTY,
    _WIDGET_EXPANDED_CHARS,
    _WIDGET_LINES,
    _WIDGET_MAX_BYTES,
)


class ReminderWidget:
    """Lays out the open reminders, since a widget can only show ready-made text."""

    # region Public Functions
    def view(self, reminders: list[dict]) -> dict[str, str]:
        """The text for both sizes of the widget.

        Args:
            reminders: Every reminder, in the order the app lists them.

        Returns:
            ``card`` and ``expanded``, one reminder to a line.
        """
        open_texts: list[str] = [" ".join(r["text"].split()) for r in reminders if not r["done"]]
        return {
            "card": self._lines(open_texts, _WIDGET_CARD_CHARS),
            "expanded": self._lines(open_texts, _WIDGET_EXPANDED_CHARS),
        }
    # endregion Public Functions

    # region Protected Functions
    def _lines(self, texts: list[str], width: int) -> str:
        """*texts* as lines of at most *width* characters, saying how many are left out."""
        shown: int = len(texts) if len(texts) <= _WIDGET_LINES else _WIDGET_LINES - 1
        lines: list[str] = [self._line(text, width) for text in texts[:shown]]
        if shown < len(texts):
            lines.append(f"+{len(texts) - shown} more")
        result: str = "\n".join(lines) or _WIDGET_EMPTY
        # The glasses refuse a longer text, and a cut may not split a character.
        return result.encode("utf-8")[:_WIDGET_MAX_BYTES].decode("utf-8", errors="ignore")

    def _line(self, text: str, width: int) -> str:
        """One reminder, cut short so it stays on its line."""
        line: str = f"- {text}"
        return line if len(line) <= width else line[: width - 3].rstrip() + "..."
    # endregion Protected Functions
