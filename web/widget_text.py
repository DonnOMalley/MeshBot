"""Fitting text into an O'MalleyLand dashboard widget."""
from __future__ import annotations

from common.constants import _WIDGET_MAX_BYTES


class WidgetText:
    """What every widget's text has to obey: short lines and a size limit."""

    # region Protected Functions
    def _line(self, text: str, width: int) -> str:
        """*text* cut short so it stays on its line."""
        return text if len(text) <= width else text[: width - 3].rstrip() + "..."

    def _fitted(self, lines: list[str]) -> str:
        """*lines* as one text the glasses will take, without splitting a character."""
        return "\n".join(lines).encode("utf-8")[:_WIDGET_MAX_BYTES].decode("utf-8", errors="ignore")
    # endregion Protected Functions
