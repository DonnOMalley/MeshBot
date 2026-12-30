"""Read-only access to the topic documents the musings-agent writes."""
from __future__ import annotations

import os

from common.constants import _MUSINGS_TOPICS_SUBDIR


class MusingsReader:
    """Parses the Markdown documents in the ``topics`` folder of the musings folder.

    The format is written by the musings-agent's ``store.py``: a front matter
    block, an ``## Abstract`` section and an ``## Entries`` section holding one
    ``### <time>`` heading and quoted words per entry. Symlinks are skipped, so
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
        self._folder = os.path.join(folder, _MUSINGS_TOPICS_SUBDIR)
    # endregion Constructor

    # region Public Functions
    def topics(self) -> list[dict] | None:
        """Every readable topic, newest first.

        Returns:
            None when the folder can't be read. A folder with nothing filed yet
            gives an empty list.
        """
        result: list[dict] | None = None
        root: str = os.path.dirname(self._folder)
        if os.path.isdir(root) and not os.path.islink(self._folder):
            result = []
            if os.path.isdir(self._folder):
                with os.scandir(self._folder) as found:
                    for item in found:
                        topic: dict | None = self._read(item)
                        if topic is not None:
                            result.append(topic)
            result.sort(key=lambda t: str(t["updated"]), reverse=True)
        return result
    # endregion Public Functions

    # region Protected Functions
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
            topic = {
                "slug": slug,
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
