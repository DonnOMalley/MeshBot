from __future__ import annotations
import json
import os
import random

from common.constants import (
    _MESH_MAX_MESSAGE_CHARS,
    _SURVIVAL_CITE_PAGE,
    _SURVIVAL_REPLY,
    _SURVIVAL_TIPS_FILE,
    _SURVIVAL_TOPICS_REPLY,
    _SURVIVAL_UNAVAILABLE,
)


class SurvivalTips:
    """Reads the survival tips file shared by the ``!tips`` command and the dashboard."""

    # region Protected Variables
    _sources: dict[str, dict]
    _topics: list[dict]
    # endregion Protected Variables

    # region Constructor
    def __init__(self, path: str = _SURVIVAL_TIPS_FILE) -> None:
        """Loads the tips; a missing or bad file leaves the list empty.

        Args:
            path: The JSON file holding the sources and topics.
        """
        self._sources = {}
        self._topics = []
        try:
            with open(os.path.abspath(path), "r", encoding="utf-8") as handle:
                content: dict = json.load(handle)
            self._sources = content["sources"]
            self._topics = content["topics"]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(f"[TIPS] Survival tips unavailable: {exc}")
    # endregion Constructor

    # region Public Functions
    def topics(self) -> list[dict]:
        """Returns the topics, each with its ``key``, ``title`` and ``tips``."""
        return self._topics

    def source(self, key: str) -> dict | None:
        """Returns the source named *key*, or None when there is no such source."""
        return self._sources.get(key)

    def reply(self, params: str) -> str:
        """Builds the ``!tips`` reply.

        Args:
            params: The text after the command; a topic key, in any case.

        Returns:
            A random tip from that topic with its source, or the list of topics
            when no topic matches. Always fits one mesh message.
        """
        wanted: str = params.strip().lower()
        topic: dict | None = next((t for t in self._topics if t["key"] == wanted), None)
        message: str = _SURVIVAL_UNAVAILABLE
        if topic is not None:
            tip: dict = random.choice(topic["tips"])
            cite: str = self._sources[tip["source"]]["short"]
            if tip["page"]:
                cite += _SURVIVAL_CITE_PAGE.format(page=tip["page"])
            message = _SURVIVAL_REPLY.format(title=topic["title"], text=tip["text"], cite=cite)
        elif self._topics:
            message = _SURVIVAL_TOPICS_REPLY.format(topics=", ".join(t["key"] for t in self._topics))
        return message.encode("utf-8")[:_MESH_MAX_MESSAGE_CHARS].decode("utf-8", errors="ignore")
    # endregion Public Functions
