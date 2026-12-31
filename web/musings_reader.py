"""Read-only access to the topic documents the musings-agent writes."""
from __future__ import annotations

import os

from common.constants import (
    _MUSINGS_PRIORITIES,
    _MUSINGS_PROMPTS_SUBDIR,
    _MUSINGS_SPACES,
    _MUSINGS_TOPICS_SUBDIR,
)


class MusingsReader:
    """Parses the Markdown documents in ``work``, ``personal`` and ``robotics``.

    The format is written by the musings-agent's ``store.py``: a front matter
    block, an ``## Abstract`` section and an ``## Entries`` section holding one
    ``### <time>`` heading and quoted words per entry. A topic's Claude Code
    prompt is the file of the same name in ``prompts``. Symlinks are skipped, so
    nothing outside the folder is ever read.
    """

    # Markers of the document format.
    _ABSTRACT: str = "\n## Abstract\n\n"
    _ENTRIES: str = "\n## Entries\n"
    _ENTRY: str = "\n### "
    _SUFFIX: str = ".md"

    # region Protected Variables
    _folder: str
    # endregion Protected Variables

    # region Constructor
    def __init__(self, folder: str) -> None:
        """Initialises the reader.

        Args:
            folder: The musings folder.
        """
        self._folder = folder
    # endregion Constructor

    # region Public Functions
    def topics(self) -> list[dict] | None:
        """Every readable topic, newest first.

        Returns:
            None when the folder can't be read. A folder with nothing filed yet
            gives an empty list.
        """
        result: list[dict] | None = None
        if os.path.isdir(self._folder):
            result = []
            for space in _MUSINGS_SPACES:
                result.extend(self._space_topics(space))
            result.sort(key=lambda t: str(t["updated"]), reverse=True)
        return result
    # endregion Public Functions

    # region Protected Functions
    def _space_topics(self, space: str) -> list[dict]:
        """The topics filed as *space*, each labelled with it."""
        result: list[dict] = []
        parent: str = os.path.join(self._folder, space)
        topics: str = os.path.join(parent, _MUSINGS_TOPICS_SUBDIR)
        if not os.path.islink(parent) and not os.path.islink(topics) and os.path.isdir(topics):
            with os.scandir(topics) as found:
                for item in found:
                    topic: dict | None = self._read(item)
                    if topic is not None:
                        result.append({**topic, "space": space, "prompt": self._prompt(parent, item.name)})
        return result

    def _prompt(self, parent: str, name: str) -> str:
        """The topic's prompt, or "" while the musings-agent has not written one."""
        result: str = ""
        folder: str = os.path.join(parent, _MUSINGS_PROMPTS_SUBDIR)
        path: str = os.path.join(folder, name)
        if not os.path.islink(folder) and not os.path.islink(path) and os.path.isfile(path):
            try:
                with open(path, encoding="utf-8") as file:
                    result = file.read()
            except (OSError, UnicodeDecodeError):
                result = ""
        return result

    def _read(self, item: os.DirEntry) -> dict | None:
        """One topic, or None when *item* is not a topic document."""
        text: str = ""
        if item.name.endswith(self._SUFFIX) and item.is_file(follow_symlinks=False):
            try:
                with open(item.path, encoding="utf-8") as file:
                    text = file.read()
            except (OSError, UnicodeDecodeError):
                text = ""
        front, marker, rest = text.partition(self._ABSTRACT)
        abstract, entries_marker, entries = rest.partition(self._ENTRIES)
        topic: dict | None = None
        if front.startswith("---\n") and marker and entries_marker:
            meta: dict[str, str] = dict(line.split(": ", 1) for line in front.splitlines() if ": " in line)
            slug: str = item.name[: -len(self._SUFFIX)]
            priority: str = meta.get("priority", "")
            topic = {
                "slug": slug,
                "id": int(meta["id"]) if meta.get("id", "").isdecimal() else None,
                "started": meta.get("started", ""),
                "completed": meta.get("completed", ""),
                "priority": priority if priority in _MUSINGS_PRIORITIES else _MUSINGS_PRIORITIES[-1],
                "title": meta.get("title", slug),
                "category": meta.get("category", ""),
                "tags": [t.strip() for t in meta.get("tags", "").split(",") if t.strip()],
                "created": meta.get("created", ""),
                "updated": meta.get("updated", ""),
                "abstract": abstract.strip(),
                "entries": [self._entry(block) for block in entries.split(self._ENTRY)[1:]],
            }
        return topic

    def _entry(self, block: str) -> dict[str, str]:
        """One entry's time and words."""
        when, _, body = block.partition("\n")
        words: str = "\n".join(line[1:].removeprefix(" ") for line in body.splitlines() if line.startswith(">"))
        return {"when": when.strip(), "words": words}
    # endregion Protected Functions
