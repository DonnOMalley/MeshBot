"""The Claude Code prompt that asks for a musing to be implemented."""
from __future__ import annotations

from common.constants import _MUSINGS_PROMPT_ACCOUNTS, _MUSINGS_PROMPT_TEMPLATE, _MUSINGS_PROMPT_WORK_SPACE


class MusingPrompt:
    """Writes the prompt from a topic as ``MusingsReader`` returns it.

    It is built on the server, so anything that can read ``/api/musings`` gets
    the same prompt the page copies.
    """

    # Shown for a field the musing leaves empty.
    _EMPTY: str = "none"
    # Starts each line of the musing's words.
    _QUOTE: str = "> "

    # region Public Functions
    def build(self, topic: dict) -> str:
        """The prompt for one musing.

        Args:
            topic: A topic with its space, id, title, category, tags, priority,
                abstract and entries.

        Returns:
            The prompt as Markdown.
        """
        space: str = topic["space"]
        key: str = space if space == _MUSINGS_PROMPT_WORK_SPACE else "personal"
        result: str = _MUSINGS_PROMPT_TEMPLATE.format(
            space=space,
            number=topic["id"] or self._EMPTY,
            title=topic["title"],
            category=topic["category"] or self._EMPTY,
            tags=", ".join(topic["tags"]) or self._EMPTY,
            priority=topic["priority"],
            abstract=topic["abstract"] or self._EMPTY,
            entries="\n\n".join(self._quoted(entry) for entry in topic["entries"]) or self._EMPTY,
            account=_MUSINGS_PROMPT_ACCOUNTS[key],
        )
        return result
    # endregion Public Functions

    # region Protected Functions
    def _quoted(self, entry: dict[str, str]) -> str:
        """One entry: its time, then its words as a quote."""
        words: str = "\n".join(self._QUOTE + line for line in entry["words"].splitlines())
        return f"{entry['when']}\n{words}"
    # endregion Protected Functions
