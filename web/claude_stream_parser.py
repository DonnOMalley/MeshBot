"""Turns Claude Code's ``--output-format stream-json`` records into page events."""
from __future__ import annotations

import json

from common.constants import (
    _CLAUDE_RUN_TOOL_RESULT_MAX_LEN,
    _CLAUDE_TEXT_MAX_LEN,
    _CLAUDE_TOOL_INPUT_MAX_LEN,
)

# Fields of a tool call's input that say the most about it, best first.
_TOOL_SUMMARY_KEYS: tuple[str, ...] = ("description", "command", "file_path", "pattern", "url", "query", "prompt")
_CLIP_MARK: str = "…"


class ClaudeStreamParser:
    """Converts one stream-json record into zero or more small, display-ready events.

    Each event is a dict with a ``kind``: ``init``, ``text``, ``tool``,
    ``tool_result`` or ``result``. Records the page has no use for (thinking,
    rate-limit notices, partial deltas) produce nothing. The stream format is
    internal to Claude Code, so unknown shapes are skipped rather than raising.
    """

    # region Protected Functions
    @staticmethod
    def _clip(text: str, limit: int) -> str:
        """Shortens *text* to *limit* characters, marking the cut."""
        result: str = text if len(text) <= limit else text[:limit] + _CLIP_MARK
        return result

    @staticmethod
    def _tool_summary(tool_input: object) -> str:
        """The most telling field of a tool call's input, else its JSON."""
        result: str = ""
        if isinstance(tool_input, dict):
            for key in _TOOL_SUMMARY_KEYS:
                value: object = tool_input.get(key)
                if not result and isinstance(value, str) and value.strip():
                    result = value
        if not result:
            result = json.dumps(tool_input, ensure_ascii=False)
        return result

    @staticmethod
    def _result_text(content: object) -> str:
        """Plain text of a tool result, whose content is a string or a list of blocks."""
        result: str = ""
        if isinstance(content, str):
            result = content
        elif isinstance(content, list):
            parts: list[str] = []
            for block in content:
                if isinstance(block, dict) and block.get("type") == "text":
                    parts.append(str(block.get("text", "")))
                elif isinstance(block, dict):
                    parts.append("[" + str(block.get("type", "content")) + "]")
            result = "\n".join(parts)
        return result

    @classmethod
    def _assistant_events(cls, message: dict) -> list[dict]:
        """Text and tool-call events from an assistant message."""
        events: list[dict] = []
        content: object = message.get("content")
        blocks: list = content if isinstance(content, list) else []
        for block in blocks:
            kind: object = block.get("type") if isinstance(block, dict) else None
            if kind == "text" and str(block.get("text", "")).strip():
                events.append({"kind": "text", "text": cls._clip(str(block["text"]), _CLAUDE_TEXT_MAX_LEN)})
            elif kind == "tool_use":
                events.append({
                    "kind": "tool",
                    "id": str(block.get("id", "")),
                    "name": str(block.get("name", "")),
                    "summary": cls._clip(cls._tool_summary(block.get("input")), _CLAUDE_TOOL_INPUT_MAX_LEN),
                    "input": cls._clip(json.dumps(block.get("input"), ensure_ascii=False, indent=1), _CLAUDE_RUN_TOOL_RESULT_MAX_LEN),
                })
        return events

    @classmethod
    def _user_events(cls, message: dict) -> list[dict]:
        """Tool-result events from the user message Claude Code adds after each tool call."""
        events: list[dict] = []
        content: object = message.get("content")
        blocks: list = content if isinstance(content, list) else []
        for block in blocks:
            if isinstance(block, dict) and block.get("type") == "tool_result":
                events.append({
                    "kind": "tool_result",
                    "tool_use_id": str(block.get("tool_use_id", "")),
                    "is_error": bool(block.get("is_error")),
                    "text": cls._clip(cls._result_text(block.get("content")), _CLAUDE_RUN_TOOL_RESULT_MAX_LEN),
                })
        return events

    @classmethod
    def _final_event(cls, record: dict) -> dict:
        """The closing summary: outcome, final answer, cost, time, turns and denied tools."""
        denials: list[dict] = []
        raw_denials: object = record.get("permission_denials")
        for denial in raw_denials if isinstance(raw_denials, list) else []:
            if isinstance(denial, dict):
                denials.append({
                    "tool": str(denial.get("tool_name", "")),
                    "summary": cls._clip(cls._tool_summary(denial.get("tool_input")), _CLAUDE_TOOL_INPUT_MAX_LEN),
                })
        usage: object = record.get("usage")
        event: dict = {
            "kind": "result",
            "subtype": str(record.get("subtype", "")),
            "is_error": bool(record.get("is_error")),
            "text": cls._clip(str(record.get("result") or ""), _CLAUDE_TEXT_MAX_LEN),
            "cost_usd": record.get("total_cost_usd") if isinstance(record.get("total_cost_usd"), (int, float)) else None,
            "duration_ms": record.get("duration_ms") if isinstance(record.get("duration_ms"), int) else None,
            "num_turns": record.get("num_turns") if isinstance(record.get("num_turns"), int) else None,
            "session_id": str(record.get("session_id") or ""),
            "denials": denials,
            "usage": {k: v for k, v in usage.items() if isinstance(v, int)} if isinstance(usage, dict) else {},
        }
        return event
    # endregion Protected Functions

    # region Public Functions
    @classmethod
    def parse(cls, record: object) -> list[dict]:
        """Events for one decoded stream-json record.

        Args:
            record: One JSON value read from a line of Claude Code's output.

        Returns:
            The events to show, possibly empty.
        """
        events: list[dict] = []
        if isinstance(record, dict):
            kind: object = record.get("type")
            message: object = record.get("message")
            if kind == "system" and record.get("subtype") == "init":
                events.append({
                    "kind": "init",
                    "session_id": str(record.get("session_id") or ""),
                    "model": str(record.get("model") or ""),
                    "cwd": str(record.get("cwd") or ""),
                    "permission_mode": str(record.get("permissionMode") or ""),
                })
            elif kind == "assistant" and isinstance(message, dict):
                events = cls._assistant_events(message)
            elif kind == "user" and isinstance(message, dict):
                events = cls._user_events(message)
            elif kind == "result":
                events.append(cls._final_event(record))
        return events
    # endregion Public Functions
