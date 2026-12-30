"""Tests for the Claude sessions page (/claude) and the admin login that guards it."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
import unittest
from unittest.mock import MagicMock

from meshtastic import channel_pb2

from web.web_server import WebServer  # first: it reloads web.claude_sessions on import
from web.claude_session_guard import ClaudeSessionGuard
from web.claude_session_purger import ClaudeSessionPurger
from web.claude_sessions import ClaudeSessionReader

SID: str = "11111111-2222-3333-4444-555555555555"
USERNAME: str = "donn"
PASSCODE: str = "admin only"


def _write_session(home: str, session_id: str = SID, pid: int | None = None) -> None:
    folder: str = os.path.join(home, "projects", "-home-me-proj")
    os.makedirs(folder, exist_ok=True)
    records: list[dict] = [
        {"type": "user", "timestamp": "2026-11-26T10:00:00Z", "cwd": "/home/me/proj", "message": {"role": "user", "content": "Fix the map page"}},
        {"type": "assistant", "timestamp": "2026-11-26T10:00:05Z", "message": {
            "model": "claude-opus-5-5",
            "usage": {"input_tokens": 10, "cache_creation_input_tokens": 100, "cache_read_input_tokens": 1000, "output_tokens": 50},
            "content": [{"type": "thinking", "thinking": "private"}, {"type": "text", "text": "Looking now."},
                        {"type": "tool_use", "name": "Bash", "input": {"command": "ls web"}}]}},
        {"type": "user", "timestamp": "2026-11-26T10:00:06Z", "message": {"role": "user", "content": [
            {"type": "tool_result", "content": "SECRET_TOKEN=abc123"}]}},
        {"type": "ai-title", "aiTitle": "Map page fix"},
        "not json at all",
        {"type": "cost-state", "totalCostUSD": "0.42"},
    ]
    with open(os.path.join(folder, session_id + ".jsonl"), "w", encoding="utf-8") as f:
        for rec in records:
            f.write((rec if isinstance(rec, str) else json.dumps(rec)) + "\n")
    if pid is not None:
        os.makedirs(os.path.join(home, "sessions"), exist_ok=True)
        with open(os.path.join(home, "sessions", f"{pid}.json"), "w", encoding="utf-8") as f:
            json.dump({"pid": pid, "sessionId": session_id, "status": "busy", "cwd": "/home/me/proj"}, f)


class ClaudeSessionReaderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.home: str = tempfile.mkdtemp()
        self.reader = ClaudeSessionReader(self.home)

    def tearDown(self) -> None:
        shutil.rmtree(self.home, ignore_errors=True)

    def test_empty_home(self) -> None:
        self.assertEqual(self.reader.list_sessions(), [])
        self.assertEqual(self.reader.live_sessions(), [])

    def test_summary(self) -> None:
        _write_session(self.home)
        [s] = self.reader.list_sessions()
        self.assertEqual(s["id"], SID)
        self.assertEqual(s["title"], "Map page fix")
        self.assertEqual(s["cwd"], "/home/me/proj")
        self.assertEqual(s["first_prompt"], "Fix the map page")
        self.assertEqual(s["turns"], 1)
        self.assertEqual(s["models"], {"claude-opus-5-5": 1})
        self.assertEqual(s["tokens"]["cache_read_input_tokens"], 1000)
        self.assertEqual(s["cost_usd"], 0.42)
        self.assertIsNone(s["live"])

    def test_a_given_title_beats_the_generated_one(self) -> None:
        _write_session(self.home)
        path: str = os.path.join(self.home, "projects", "-home-me-proj", SID + ".jsonl")
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "custom-title", "customTitle": "Musings"}) + "\n")
            f.write(json.dumps({"type": "ai-title", "aiTitle": "Something else"}) + "\n")
        [s] = self.reader.list_sessions()
        self.assertEqual(s["title"], "Musings")

    def test_live_status_and_stale_pid(self) -> None:
        _write_session(self.home, pid=os.getpid())
        self.assertEqual(self.reader.list_sessions()[0]["live"], "busy")
        _write_session(self.home, pid=2**22 + 12345)  # no such process: ignored
        self.assertEqual(len(self.reader.live_sessions()), 1)

    def test_conversation_has_no_tool_results_or_thinking(self) -> None:
        _write_session(self.home)
        detail: dict = self.reader.get_session(SID)
        roles: list[str] = [m["role"] for m in detail["messages"]]
        self.assertEqual(roles, ["user", "assistant", "tool"])
        self.assertEqual(detail["messages"][2]["text"], "ls web")
        text: str = json.dumps(detail)
        self.assertNotIn("SECRET_TOKEN", text)
        self.assertNotIn("private", text)

    def test_subagent_tokens_are_counted(self) -> None:
        _write_session(self.home)
        self.assertEqual(self.reader.list_sessions()[0]["tokens"]["output_tokens"], 50)
        sub_dir: str = os.path.join(self.home, "projects", "-home-me-proj", SID, "subagents")
        os.makedirs(sub_dir)
        with open(os.path.join(sub_dir, "agent-a1.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "assistant", "message": {"model": "claude-haiku-5-5", "usage": {
                "input_tokens": 1, "cache_creation_input_tokens": 2, "cache_read_input_tokens": 3, "output_tokens": 7}}}) + "\n")
        s: dict = self.reader.list_sessions()[0]  # cache must notice the new subagent file
        self.assertEqual(s["subagents"], 1)
        self.assertEqual(s["tokens"], {"input_tokens": 11, "cache_creation_input_tokens": 102, "cache_read_input_tokens": 1003, "output_tokens": 57})
        self.assertEqual(s["subagent_tokens"]["output_tokens"], 7)
        self.assertEqual(s["models"], {"claude-opus-5-5": 1}, "turns and models stay the main session's")

    def test_bad_ids(self) -> None:
        _write_session(self.home)
        for bad in ("../../etc/passwd", "*", "AAAAAAAA-2222-3333-4444-555555555555", SID + "\n", ""):
            self.assertIsNone(self.reader.get_session(bad))
        self.assertIsNone(self.reader.get_session("99999999-2222-3333-4444-555555555555"))

    def test_cache_notices_changes(self) -> None:
        _write_session(self.home)
        self.assertEqual(self.reader.list_sessions()[0]["title"], "Map page fix")
        path: str = os.path.join(self.home, "projects", "-home-me-proj", SID + ".jsonl")
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "ai-title", "aiTitle": "Renamed"}) + "\n")
        self.assertEqual(self.reader.list_sessions()[0]["title"], "Renamed")
        os.remove(path)
        self.assertEqual(self.reader.list_sessions(), [])


class AdminAndClaudePageTests(unittest.TestCase):
    """The admin login guards the Administration pages (Console, Claude)."""

    def _write_config(self, username: str | None = USERNAME, password: str | None = PASSCODE) -> None:
        with open(self.config_path, "w", encoding="utf-8") as f:
            f.write("[meshbot]\nbot_name = TestBot\nEventsPasscode = events pass\n")
            if username is not None:
                f.write(f"AdminUsername = {username}\n")
            if password is not None:
                f.write(f"AdminPassword = {password}\n")

    def setUp(self) -> None:
        self.dir: str = tempfile.mkdtemp()
        self.home: str = os.path.join(self.dir, "claude-home")
        _write_session(self.home)
        self.config_path: str = os.path.join(self.dir, "meshbot.config")
        self._write_config()
        channel = channel_pb2.Channel()
        channel.settings.name = "Test"
        self.server = WebServer(
            node_db=MagicMock(), iface=MagicMock(), channel=channel, config=MagicMock(),
            bot_name="TestBot", tile_cache=MagicMock(), data_dir=self.dir,
            passphrase="test-passphrase", config_file=self.config_path,
        )
        self.server._claude_reader = ClaudeSessionReader(self.home)
        self.server._claude_guard = ClaudeSessionGuard(
            self.home, os.path.join(self.home, "tmp"), os.path.join(self.home, "proc")
        )
        self.server._claude_purger = ClaudeSessionPurger(
            self.home, os.path.join(self.home, "tmp"), os.path.join(self.home, "cache")
        )
        self.client = self.server._app.test_client()

    def tearDown(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def _sign_in(self, password: str = PASSCODE, username: str = USERNAME, next_path: str = "/claude"):
        return self.client.post("/admin/login", data={"username": username, "password": password, "next": next_path})

    def test_menus(self) -> None:
        html: str = self.client.get("/").get_data(as_text=True)
        # Mesh menu holds Settings and Bot Test; About is a plain icon link, not a menu.
        mesh: str = html[html.index("nav-dropdown-left"):html.index('href="/joy"')]
        for href in ('href="/settings"', 'href="/dm"'):
            self.assertIn(href, mesh)
        self.assertIn('class="nav-link nav-about', html)
        self.assertNotIn("nav-settings", html)
        # Signed out: Administration is a sign-in link and hides its pages.
        self.assertIn('href="/admin/login"', html)
        self.assertNotIn('href="/claude"', html)
        self.assertNotIn('href="/console"', html)
        self._sign_in()
        html = self.client.get("/").get_data(as_text=True)
        for href in ('href="/console"', 'href="/claude"', 'href="/admin/logout"'):
            self.assertIn(href, html)
        self.assertNotIn("/admin/login", html)

    def test_pages_redirect_to_sign_in(self) -> None:
        for path in ("/claude", "/console"):
            res = self.client.get(path)
            self.assertEqual(res.status_code, 302)
            self.assertTrue(res.headers["Location"].endswith(f"/admin/login?next={path}"))
        page = self.client.get("/admin/login?next=/claude")
        self.assertEqual(page.status_code, 200)
        self.assertIn('name="password"', page.get_data(as_text=True))
        self.assertEqual(page.headers.get("Cache-Control"), "no-store")

    def test_signed_out_gets_nothing(self) -> None:
        for url in ("/api/claude/sessions", f"/api/claude/sessions/{SID}", "/api/console"):
            res = self.client.get(url)
            self.assertEqual(res.status_code, 403)
            self.assertTrue(res.get_json()["auth_required"])
            self.assertNotIn("Map page fix", res.get_data(as_text=True))

    def test_sign_in_and_read(self) -> None:
        res = self._sign_in()
        self.assertEqual(res.status_code, 302)
        self.assertTrue(res.headers["Location"].endswith("/claude"))
        self.assertIn('src="/static/claude.js"', self.client.get("/claude").get_data(as_text=True))
        self.assertEqual(self.client.get("/console").status_code, 200)
        self.assertEqual(self.client.get("/api/console").status_code, 200)
        res = self.client.get("/api/claude/sessions")
        self.assertEqual(res.headers.get("Cache-Control"), "no-store")
        self.assertEqual(res.get_json()["sessions"][0]["title"], "Map page fix")
        detail = self.client.get(f"/api/claude/sessions/{SID}").get_json()
        self.assertEqual(detail["messages"][0]["text"], "Fix the map page")
        self.assertEqual(self.client.get("/api/claude/sessions/99999999-2222-3333-4444-555555555555").status_code, 404)

    def _make_quiet(self) -> None:
        then: float = time.time() - 3600
        for folder, _folders, files in os.walk(os.path.join(self.home, "projects")):
            for path in [folder, *(os.path.join(folder, name) for name in files)]:
                os.utime(path, (then, then))

    def test_recent_session_is_not_deleted(self) -> None:
        self._sign_in()
        url: str = f"/api/claude/sessions/{SID}"
        self.assertIn("active recently", self.client.get(url).get_json()["delete_blocked"])
        self.assertEqual(self.client.delete(url, json={}).status_code, 409)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_delete_needs_admin_and_json(self) -> None:
        url: str = f"/api/claude/sessions/{SID}"
        self.assertEqual(self.client.delete(url, json={}).status_code, 403)
        self._sign_in()
        self.assertEqual(self.client.delete(url).status_code, 415)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_delete_session(self) -> None:
        self._sign_in()
        self._make_quiet()
        url: str = f"/api/claude/sessions/{SID}"
        self.assertEqual(self.client.delete(url, json={}).status_code, 200)
        self.assertEqual(self.client.get("/api/claude/sessions").get_json()["sessions"], [])
        self.assertEqual(self.client.delete(url, json={}).status_code, 404)

    def _pinned(self) -> bool:
        return self.client.get("/api/claude/sessions").get_json()["sessions"][0]["pinned"]

    def test_pin_and_unpin(self) -> None:
        self._sign_in()
        url: str = f"/api/claude/sessions/{SID}/pin"
        self.assertFalse(self._pinned())
        for value in (True, False):
            self.assertEqual(self.client.put(url, json={"pinned": value}).status_code, 200)
            self.assertEqual(self._pinned(), value)

    def test_pin_is_checked(self) -> None:
        url: str = f"/api/claude/sessions/{SID}/pin"
        self.assertEqual(self.client.put(url, json={"pinned": True}).status_code, 403)
        self._sign_in()
        self.assertEqual(self.client.put(url).status_code, 415)
        self.assertEqual(self.client.put(url, json={"pinned": "yes"}).status_code, 400)
        other: str = "/api/claude/sessions/99999999-2222-3333-4444-555555555555/pin"
        self.assertEqual(self.client.put(other, json={"pinned": True}).status_code, 404)
        self.assertFalse(self._pinned())

    def test_delete_forgets_the_pin(self) -> None:
        self._sign_in()
        self._make_quiet()
        self.client.put(f"/api/claude/sessions/{SID}/pin", json={"pinned": True})
        self.client.delete(f"/api/claude/sessions/{SID}", json={})
        self.assertEqual(self.server._claude_pins.pinned(), set())

    def test_delete_holds_the_session_lock(self) -> None:
        self._sign_in()
        self._make_quiet()
        held: list[bool] = []
        self.server._claude_purger.purge = lambda _sid: held.append(self.server._claude_session_lock.locked()) or 0
        self.client.delete(f"/api/claude/sessions/{SID}", json={})
        self.assertEqual(held, [True])

    def test_running_session_is_not_deleted(self) -> None:
        self._sign_in()
        _write_session(self.home, pid=os.getpid())
        url: str = f"/api/claude/sessions/{SID}"
        self.assertEqual(self.client.delete(url, json={}).status_code, 409)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_wrong_username_or_password(self) -> None:
        self.assertEqual(self._sign_in("nope").status_code, 401)
        res = self._sign_in(username="someone")
        self.assertEqual(res.status_code, 401)
        self.assertIn("username or password", res.get_data(as_text=True))
        self.assertEqual(self.client.get("/api/claude/sessions").status_code, 403)

    def test_next_never_leaves_the_site(self) -> None:
        for bad in ("https://evil.example", "//evil.example", "/\\evil.example", "/admin/logout"):
            res = self._sign_in(next_path=bad)
            self.assertEqual(res.headers["Location"], "/admin", bad)
            self.client.get("/admin/logout")

    def test_events_passcode_and_admin_are_separate(self) -> None:
        self.assertEqual(self.client.post("/api/events/auth", json={"passcode": "events pass"}).status_code, 200)
        self.assertEqual(self.client.get("/api/claude/sessions").status_code, 403)
        self.assertEqual(self._sign_in("events pass").status_code, 401)
        self.client.delete("/api/events/auth")
        self._sign_in()
        self.assertFalse(self.client.get("/api/events/auth").get_json()["editor"])

    def test_wrong_password_lockout(self) -> None:
        for _ in range(5):
            self.assertEqual(self._sign_in("nope").status_code, 401)
        self.assertEqual(self._sign_in().status_code, 429)
        # The admin lockout is separate from the Events one.
        self.assertEqual(self.client.post("/api/events/auth", json={"passcode": "events pass"}).status_code, 200)

    def test_sign_out_and_login_change(self) -> None:
        self._sign_in()
        self.assertEqual(self.client.get("/admin/logout").status_code, 302)
        self.assertEqual(self.client.get("/api/claude/sessions").status_code, 403)
        self._sign_in()
        self._write_config(password="new one")
        self.assertEqual(self.client.get("/api/claude/sessions").status_code, 403)
        self._sign_in("new one")
        self._write_config(username="other", password="new one")
        self.assertEqual(self.client.get("/api/claude/sessions").status_code, 403)

    def test_no_login_turns_administration_off(self) -> None:
        for username, password in ((None, PASSCODE), (USERNAME, None)):
            self._write_config(username, password)
            self.assertIn("Administration is turned off", self.client.get("/admin/login").get_data(as_text=True))
            self.assertEqual(self._sign_in().status_code, 200)  # form shown again, not signed in
            self.assertIn("AdminPassword", self.client.get("/api/claude/sessions").get_json()["error"])


if __name__ == "__main__":
    unittest.main()
