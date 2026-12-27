"""Tests for Claude requests from the Claude page: the stream parser, runs, and the API."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest.mock import MagicMock

from meshtastic import channel_pb2

from web.web_server import WebServer  # first: it reloads the web.claude_* modules on import
from web.claude_run_error import ClaudeRunError
from web.claude_runner import ClaudeRunner
from web.claude_sessions import ClaudeSessionReader
from web.claude_stream_parser import ClaudeStreamParser
from tests.test_claude import PASSCODE, SID, USERNAME, _write_session

ALL_MODES: list[str] = ["dontAsk", "plan", "acceptEdits", "bypassPermissions"]
WAIT_SECONDS: float = 15.0

# Stands in for `claude -p`: records its arguments, folder and stdin, then
# prints stream-json. The prompt picks the behaviour: "sleep", "fail" or normal.
FAKE_CLAUDE: str = r'''#!{python}
import json, os, sys, time
prompt = sys.stdin.read()
with open(os.environ["FAKE_CLAUDE_LOG"], "w") as f:
    json.dump({{"argv": sys.argv[1:], "cwd": os.getcwd(), "prompt": prompt}}, f)
def emit(rec):
    print(json.dumps(rec), flush=True)
if prompt == "fail":
    print("boom: not logged in", file=sys.stderr)
    sys.exit(3)
emit({{"type": "system", "subtype": "init", "session_id": "{sid}", "model": "claude-opus-5-5", "cwd": os.getcwd(), "permissionMode": "dontAsk"}})
if prompt == "sleep":
    time.sleep(60)
emit({{"type": "assistant", "message": {{"content": [
    {{"type": "thinking", "thinking": "hidden"}},
    {{"type": "text", "text": "Echo: " + prompt}},
    {{"type": "tool_use", "id": "t1", "name": "Bash", "input": {{"command": "ls", "description": "List files"}}}}]}}}})
emit({{"type": "user", "message": {{"content": [{{"type": "tool_result", "tool_use_id": "t1", "is_error": True, "content": "denied"}}]}}}})
print("not json", flush=True)
emit({{"type": "rate_limit_event"}})
emit({{"type": "result", "subtype": "success", "is_error": False, "result": "Echo: " + prompt, "total_cost_usd": 0.01,
      "duration_ms": 1200, "num_turns": 2, "session_id": "{sid}", "usage": {{"input_tokens": 5, "output_tokens": 7}},
      "permission_denials": [{{"tool_name": "Bash", "tool_input": {{"command": "ls"}}}}]}})
'''


def _wait_for_events(run, count: int) -> None:
    deadline: float = time.time() + WAIT_SECONDS
    while run.snapshot(0)["next"] < count and time.time() < deadline:
        time.sleep(0.05)


def _wait_until_finished(run) -> None:
    deadline: float = time.time() + WAIT_SECONDS
    while run.is_running and time.time() < deadline:
        time.sleep(0.05)


class _FakeClaudeMixin:
    """Writes the fake `claude` into a temp folder and points FAKE_CLAUDE_LOG at a file there."""

    def _make_fake(self) -> None:
        self.tmp: str = tempfile.mkdtemp()
        self.exe: str = os.path.join(self.tmp, "claude")
        with open(self.exe, "w", encoding="utf-8") as f:
            f.write(FAKE_CLAUDE.format(python=sys.executable, sid=SID))
        os.chmod(self.exe, 0o755)
        self.log: str = os.path.join(self.tmp, "call.json")
        os.environ["FAKE_CLAUDE_LOG"] = self.log

    def _call(self) -> dict:
        with open(self.log, encoding="utf-8") as f:
            return json.load(f)


class ClaudeStreamParserTests(unittest.TestCase):
    def test_skips_unknown_and_thinking(self) -> None:
        self.assertEqual(ClaudeStreamParser.parse("text"), [])
        self.assertEqual(ClaudeStreamParser.parse({"type": "rate_limit_event"}), [])
        rec: dict = {"type": "assistant", "message": {"content": [{"type": "thinking", "thinking": "x"}, {"type": "text", "text": "  "}]}}
        self.assertEqual(ClaudeStreamParser.parse(rec), [])

    def test_tool_call_summary_and_result_blocks(self) -> None:
        [tool] = ClaudeStreamParser.parse({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "a", "name": "Read", "input": {"file_path": "/x"}}]}})
        self.assertEqual((tool["kind"], tool["name"], tool["summary"]), ("tool", "Read", "/x"))
        [res] = ClaudeStreamParser.parse({"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "a", "content": [{"type": "text", "text": "one"}, {"type": "image"}]}]}})
        self.assertEqual(res["text"], "one\n[image]")
        self.assertFalse(res["is_error"])

    def test_long_tool_result_is_clipped(self) -> None:
        [res] = ClaudeStreamParser.parse({"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "a", "content": "x" * 10000}]}})
        self.assertLess(len(res["text"]), 5000)
        self.assertTrue(res["text"].endswith("…"))


class ClaudeRunnerTests(_FakeClaudeMixin, unittest.TestCase):
    def setUp(self) -> None:
        self._make_fake()
        self.runner = ClaudeRunner()

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _start(self, prompt: str = "hello", mode: str = "dontAsk", resume: str | None = None):
        return self.runner.start(self.exe, prompt, self.tmp, mode, ALL_MODES, resume)

    def test_validation(self) -> None:
        cases: list[tuple[dict, str]] = [
            ({"executable": None}, "not found"),
            ({"prompt": "   "}, "Type a request"),
            ({"prompt": "x" * 50001}, "too long"),
            ({"cwd": "relative/path"}, "does not exist"),
            ({"cwd": "/no/such/folder"}, "does not exist"),
            ({"mode": "bypassPermissions", "allowed": ["dontAsk"]}, "not available"),
        ]
        for change, message in cases:
            args: dict = {"executable": self.exe, "prompt": "hi", "cwd": self.tmp, "mode": "dontAsk", "allowed": ALL_MODES}
            args.update(change)
            with self.assertRaises(ClaudeRunError) as ctx:
                self.runner.start(args["executable"], args["prompt"], args["cwd"], args["mode"], args["allowed"], None)
            self.assertIn(message, str(ctx.exception))
        self.assertEqual(self.runner.list_runs(), [])

    def test_full_response(self) -> None:
        run = self._start("hello there", mode="acceptEdits")
        _wait_until_finished(run)
        snap: dict = run.snapshot(0)
        self.assertEqual(snap["status"], "done")
        self.assertEqual(snap["session_id"], SID)
        kinds: list[str] = [e["kind"] for e in snap["events"]]
        self.assertEqual(kinds, ["init", "text", "tool", "tool_result", "log", "result"])
        result: dict = snap["events"][-1]
        self.assertEqual((result["cost_usd"], result["num_turns"]), (0.01, 2))
        self.assertEqual(result["denials"][0]["tool"], "Bash")
        # Prompt goes in on stdin, never on the command line.
        call: dict = self._call()
        self.assertEqual(call["prompt"], "hello there")
        self.assertEqual(call["argv"], ["-p", "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits"])
        self.assertEqual(os.path.realpath(call["cwd"]), os.path.realpath(self.tmp))
        # Polling with `after` returns only what is new.
        self.assertEqual(run.snapshot(snap["next"])["events"], [])
        # A Stop after the run ended changes nothing.
        run.stop()
        self.assertEqual(run.status, "done")

    def test_resume_argument(self) -> None:
        _wait_until_finished(self._start(resume=SID))
        self.assertEqual(self._call()["argv"][-2:], ["--resume", SID])

    def test_failure_shows_stderr(self) -> None:
        run = self._start("fail")
        _wait_until_finished(run)
        snap: dict = run.snapshot(0)
        self.assertEqual(snap["status"], "failed")
        self.assertIn("boom: not logged in", snap["events"][-1]["text"])

    def test_stop_and_active_limit(self) -> None:
        first = self._start("sleep")
        second = self._start("sleep")
        with self.assertRaises(ClaudeRunError):
            self._start("sleep")
        _wait_for_events(first, 1)  # let it print "init" before stopping it mid-run
        first.stop()
        second.stop()
        _wait_until_finished(first)
        _wait_until_finished(second)
        self.assertEqual((first.status, second.status), ("stopped", "stopped"))
        self.assertEqual([e["kind"] for e in first.snapshot(0)["events"]], ["init"])

    def test_timeout(self) -> None:
        self.runner = ClaudeRunner(timeout=0.3)
        run = self._start("sleep")
        _wait_until_finished(run)
        self.assertEqual(run.status, "timed_out")

    def test_find_executable(self) -> None:
        self.assertEqual(ClaudeRunner.find_executable(self.exe), self.exe)
        self.assertIsNone(ClaudeRunner.find_executable(os.path.join(self.tmp, "missing")))
        self.assertIsNone(ClaudeRunner.find_executable(self.log))  # exists, but not executable


class ClaudeRunApiTests(_FakeClaudeMixin, unittest.TestCase):
    def _write_config(self, extra: str = "") -> None:
        with open(self.config_path, "w", encoding="utf-8") as f:
            f.write(f"[meshbot]\nbot_name = TestBot\nAdminUsername = {USERNAME}\nAdminPassword = {PASSCODE}\n")
            f.write(f"ClaudePath = {self.exe}\n{extra}")

    def setUp(self) -> None:
        self._make_fake()
        self.home: str = os.path.join(self.tmp, "claude-home")
        _write_session(self.home)
        self.config_path: str = os.path.join(self.tmp, "meshbot.config")
        self._write_config()
        channel = channel_pb2.Channel()
        channel.settings.name = "Test"
        self.server = WebServer(
            node_db=MagicMock(), iface=MagicMock(), channel=channel, config=MagicMock(),
            bot_name="TestBot", tile_cache=MagicMock(), data_dir=self.tmp,
            passphrase="test-passphrase", config_file=self.config_path,
        )
        self.server._claude_reader = ClaudeSessionReader(self.home)
        self.server._claude_default_folder = MagicMock(return_value=self.tmp)  # stands in for ~/claude
        self.client = self.server._app.test_client()

    def tearDown(self) -> None:
        for summary in self.server._claude_runner.list_runs():
            run = self.server._claude_runner.get(summary["id"])
            run.stop()
            _wait_until_finished(run)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _sign_in(self) -> None:
        self.client.post("/admin/login", data={"username": USERNAME, "password": PASSCODE, "next": "/claude"})

    def _post(self, body: dict):
        return self.client.post("/api/claude/runs", json=body)

    def test_signed_out_gets_nothing(self) -> None:
        for res in (
            self.client.get("/api/claude/run-options"),
            self.client.get("/api/claude/runs"),
            self._post({"prompt": "hi", "cwd": self.tmp, "mode": "dontAsk"}),
            self.client.get("/api/claude/runs/0123456789abcdef"),
            self.client.post("/api/claude/runs/0123456789abcdef/stop", json={}),
        ):
            self.assertEqual(res.status_code, 403)
        self.assertFalse(os.path.exists(self.log))

    def test_options_hide_bypass_unless_allowed(self) -> None:
        self._sign_in()
        opts: dict = self.client.get("/api/claude/run-options").get_json()
        self.assertTrue(opts["available"])
        self.assertEqual([m["value"] for m in opts["modes"]], ["dontAsk", "plan", "acceptEdits"])
        self.assertEqual(opts["default_folder"], self.tmp)
        self.assertNotIn("folders", opts)
        res = self._post({"prompt": "hi", "cwd": self.tmp, "mode": "bypassPermissions"})
        self.assertEqual(res.status_code, 400)
        self._write_config("ClaudeAllowBypassPermissions = yes\n")
        opts = self.client.get("/api/claude/run-options").get_json()
        self.assertIn("bypassPermissions", [m["value"] for m in opts["modes"]])

    def test_form_posts_are_refused(self) -> None:
        self._sign_in()
        res = self.client.post("/api/claude/runs", data={"prompt": "hi", "cwd": self.tmp, "mode": "dontAsk"})
        self.assertEqual(res.status_code, 415)
        self.assertFalse(os.path.exists(self.log))

    def test_run_and_poll(self) -> None:
        self._sign_in()
        res = self._post({"prompt": "hello", "cwd": self.tmp, "mode": "dontAsk"})
        self.assertEqual(res.status_code, 201)
        run_id: str = res.get_json()["id"]
        _wait_until_finished(self.server._claude_runner.get(run_id))
        snap: dict = self.client.get(f"/api/claude/runs/{run_id}?after=0").get_json()
        self.assertEqual(snap["status"], "done")
        self.assertEqual(snap["events"][1]["text"], "Echo: hello")
        self.assertEqual(self.client.get("/api/claude/runs").get_json()["runs"][0]["id"], run_id)
        self.assertEqual(self.client.get("/api/claude/runs/not-an-id").status_code, 404)

    def test_new_request_always_runs_in_the_claude_folder(self) -> None:
        self._sign_in()
        res = self._post({"prompt": "hi", "cwd": "/no/such/folder", "mode": "dontAsk"})
        self.assertEqual(res.status_code, 201)
        _wait_until_finished(self.server._claude_runner.get(res.get_json()["id"]))
        self.assertEqual(os.path.realpath(self._call()["cwd"]), os.path.realpath(self.tmp))

    def test_missing_claude_folder_is_created(self) -> None:
        self._sign_in()
        fresh: str = os.path.join(self.tmp, "fresh", "claude")
        self.server._claude_default_folder = MagicMock(return_value=fresh)
        res = self._post({"prompt": "hi", "mode": "dontAsk"})
        self.assertEqual(res.status_code, 201)
        _wait_until_finished(self.server._claude_runner.get(res.get_json()["id"]))
        self.assertTrue(os.path.isdir(fresh))

    def test_default_folder_is_claude_in_the_home_directory(self) -> None:
        self.assertEqual(WebServer._claude_default_folder(), os.path.expanduser("~/claude"))

    def test_continue_runs_in_the_sessions_folder(self) -> None:
        self._sign_in()
        other: str = os.path.join(self.tmp, "other")
        os.makedirs(other)
        self.server._claude_reader.get_session = MagicMock(return_value={"session": {"cwd": other}})
        res = self._post({"prompt": "more", "cwd": "/ignored", "mode": "dontAsk", "resume_id": SID})
        self.assertEqual(res.status_code, 201)
        _wait_until_finished(self.server._claude_runner.get(res.get_json()["id"]))
        call: dict = self._call()
        self.assertEqual(os.path.realpath(call["cwd"]), os.path.realpath(other))
        self.assertEqual(call["argv"][-2:], ["--resume", SID])
        self.server._claude_reader.get_session = MagicMock(return_value=None)
        self.assertEqual(self._post({"prompt": "more", "mode": "dontAsk", "resume_id": SID}).status_code, 400)

    def test_stop(self) -> None:
        self._sign_in()
        run_id: str = self._post({"prompt": "sleep", "cwd": self.tmp, "mode": "dontAsk"}).get_json()["id"]
        self.assertEqual(self.client.post(f"/api/claude/runs/{run_id}/stop", json={}).status_code, 200)
        _wait_until_finished(self.server._claude_runner.get(run_id))
        self.assertEqual(self.client.get(f"/api/claude/runs/{run_id}").get_json()["status"], "stopped")

    def test_runner_survives_reload(self) -> None:
        state: dict = self.server.export_reload_state()
        channel = channel_pb2.Channel()
        other = WebServer(
            node_db=MagicMock(), iface=MagicMock(), channel=channel, config=MagicMock(),
            bot_name="TestBot", tile_cache=MagicMock(), data_dir=self.tmp,
            passphrase="test-passphrase", config_file=self.config_path,
        )
        other.import_reload_state(state)
        self.assertIs(other._claude_runner._runs, self.server._claude_runner._runs)
        self.assertIs(other._claude_session_lock, self.server._claude_session_lock)
        self.assertIs(other._claude_cleaner._lock, self.server._claude_session_lock)

    def test_forget_session_drops_its_finished_requests(self) -> None:
        self._sign_in()
        run_id: str = self._post({"prompt": "hi", "mode": "dontAsk"}).get_json()["id"]
        runner = self.server._claude_runner
        _wait_until_finished(runner.get(run_id))
        session_id: str = runner.get(run_id).summary()["session_id"]
        self.assertFalse(runner.is_session_running(session_id))
        runner.forget_session(session_id)
        self.assertIsNone(runner.get(run_id))


if __name__ == "__main__":
    unittest.main()
