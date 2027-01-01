"""Tests for reading who is still active from Pocket ID."""
from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

import requests

from web.pocket_id_directory import PocketIdDirectory

ISSUER: str = "https://id.omalleyland.com"


def _account(subject: str, groups: list[str] | None = None, disabled: bool = False) -> dict:
    names: list[str] = ["drive"] if groups is None else groups
    return {"id": subject, "disabled": disabled, "userGroups": [{"name": name} for name in names]}


def _page(accounts: list[dict], pages: int = 1, total: int | None = None) -> MagicMock:
    reply: MagicMock = MagicMock()
    reply.json.return_value = {
        "data": accounts,
        "pagination": {"totalPages": pages, "totalItems": len(accounts) if total is None else total},
    }
    return reply


class PocketIdDirectoryTests(unittest.TestCase):
    def setUp(self) -> None:
        patched = patch("web.pocket_id_directory.requests.get")
        self.get: MagicMock = patched.start()
        self.addCleanup(patched.stop)
        self.directory = PocketIdDirectory(ISSUER, "key")

    def test_says_why_each_user_is_inactive(self) -> None:
        self.get.return_value = _page([
            _account("in"), _account("out", ["meshbot_admin", "Drive"]), _account("off", disabled=True),
            {"id": "none", "disabled": False, "userGroups": None},
        ])
        self.assertEqual(self.directory.inactive_reasons(["in", "out", "off", "none", "gone"]), {
            "in": "", "out": "not in the drive group", "off": "disabled in Pocket ID",
            "none": "not in the drive group", "gone": "not in Pocket ID",
        })
        self.assertEqual(self.get.call_args.kwargs["headers"], {"X-API-Key": "key"})
        self.assertFalse(self.get.call_args.kwargs["allow_redirects"])

    def test_reads_every_page(self) -> None:
        self.get.side_effect = [_page([_account("a")], 2, 2), _page([_account("b")], 2, 2)]
        self.assertEqual(self.directory.inactive_reasons(["a", "b"]), {"a": "", "b": ""})

    def test_a_list_that_changes_between_pages_says_nothing(self) -> None:
        self.get.side_effect = [_page([_account("a")], 2, 3), _page([_account("b")], 2, 2)]
        self.assertIsNone(self.directory.inactive_reasons(["a"]))

    def test_an_answer_that_cannot_be_trusted_says_nothing(self) -> None:
        refused: MagicMock = _page([])
        refused.raise_for_status.side_effect = requests.HTTPError("401")
        garbled: MagicMock = MagicMock()
        garbled.json.side_effect = ValueError("not JSON")
        bad: list = [
            refused,
            garbled,
            _page([]),
            _page([_account("a")], total=2),
            _page([{"id": "a", "disabled": False}]),
            _page([{"id": "a", "userGroups": []}]),
            _page([_account("a")], pages=1000),
        ]
        for reply in bad:
            self.get.return_value = reply
            self.assertIsNone(self.directory.inactive_reasons(["a"]))
        self.get.side_effect = requests.ConnectionError("down")
        self.assertIsNone(self.directory.inactive_reasons(["a"]))

    def test_a_group_nobody_is_in_removes_no_one(self) -> None:
        self.get.return_value = _page([_account("a", ["Drive"]), _account("b", [])])
        self.assertIsNone(self.directory.inactive_reasons(["a", "gone"]))

    def test_a_bad_key_is_not_logged(self) -> None:
        self.get.side_effect = requests.exceptions.InvalidHeader("value was 'secret-key'")
        with self.assertLogs(level="WARNING") as logs:
            self.assertIsNone(self.directory.inactive_reasons(["a"]))
        self.assertNotIn("secret-key", "".join(logs.output))


if __name__ == "__main__":
    unittest.main()
