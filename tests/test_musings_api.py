"""The musings routes of the app API, with a stand-in musings-agent."""
from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import MagicMock, patch

from meshtastic import channel_pb2

from web.web_server import WebServer

AUTH: dict[str, str] = {"Authorization": "Bearer test-token"}
AGENT_TOKEN: str = "agent-token"


class FakeAgent(BaseHTTPRequestHandler):
    """Records each call and answers with what the test set."""

    calls: list[tuple] = []
    answer: tuple[int, dict] = (200, {"id": 1})

    def do_POST(self) -> None:
        body: dict = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeAgent.calls.append(
            (self.command, self.path, body, self.headers["Authorization"], self.headers["X-Forwarded-For"])
        )
        self.send_response(FakeAgent.answer[0])
        self.end_headers()
        self.wfile.write(json.dumps(FakeAgent.answer[1]).encode("utf-8"))

    do_PATCH = do_POST

    def log_message(self, format: str, *args: object) -> None:
        pass


class MusingsApiTest(unittest.TestCase):
    """Through the real web server, with a temporary musings folder."""

    def setUp(self) -> None:
        temp: tempfile.TemporaryDirectory = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder: str = os.path.join(temp.name, "musings")
        self.config: str = os.path.join(temp.name, "meshbot.config")
        self.token_file: str = os.path.join(temp.name, "agent-token")
        with open(self.token_file, "w", encoding="utf-8") as file:
            file.write(AGENT_TOKEN + "\n")
        self._configure(self.token_file)
        self._topic("personal", "boats", 1, "")
        self._topic("work", "desks", 2, "2026-01-03T10:00:00")
        FakeAgent.calls = []
        FakeAgent.answer = (200, {"id": 1})
        agent: ThreadingHTTPServer = ThreadingHTTPServer(("127.0.0.1", 0), FakeAgent)
        threading.Thread(target=agent.serve_forever, daemon=True).start()
        self.addCleanup(agent.server_close)
        self.addCleanup(agent.shutdown)
        channel = MagicMock()
        channel.role = channel_pb2.Channel.Role.PRIMARY
        channel.settings.name = "Test"
        # Never the real agent: it would write to the real musings folder.
        with patch("web.web_server._MUSINGS_AGENT_URL", f"http://127.0.0.1:{agent.server_port}"):
            server: WebServer = WebServer(
                node_db=MagicMock(), iface=MagicMock(), channel=channel, config=MagicMock(),
                data_dir=temp.name, config_file=self.config, bot_name="Bot", tile_cache=MagicMock(),
            )
        self.client = server._app.test_client()

    def _configure(self, token_file: str) -> None:
        with open(self.config, "w", encoding="utf-8") as file:
            file.write(
                "[meshbot]\nAppApiToken = test-token\n"
                f"MusingsFolder = {self.folder}\nMusingsAgentTokenFile = {token_file}\n"
            )

    def _topic(self, space: str, slug: str, number: int, completed: str) -> None:
        topics: str = os.path.join(self.folder, space, "topics")
        os.makedirs(topics)
        done: str = f"completed: {completed}\n" if completed else ""
        with open(os.path.join(topics, slug + ".md"), "w", encoding="utf-8") as file:
            file.write(
                f"---\nid: {number}\ntitle: {slug}\n{done}---\n\n## Abstract\n\nAbout {slug}.\n"
                "\n## Entries\n\n### 2026-01-01T10:00:00\n\n> words\n"
            )

    def _ids(self, url: str) -> list[int]:
        return sorted(m["id"] for m in self.client.get(url, headers=AUTH).get_json()["musings"])

    def test_needs_the_token(self) -> None:
        self.assertEqual(401, self.client.get("/api/v1/musings").status_code)
        self.assertEqual(401, self.client.post("/api/v1/musings", json={"text": "x"}).status_code)
        self.assertEqual([], FakeAgent.calls)

    def test_lists_completed_musings_only_on_request(self) -> None:
        self.assertEqual([1], self._ids("/api/v1/musings"))
        self.assertEqual([1, 2], self._ids("/api/v1/musings?completed=true"))

    def test_widget_lists_every_side_most_urgent_first(self) -> None:
        url: str = "/api/v1/widget/musings"
        for number, (space, slug, priority) in enumerate(
            (("work", "printer", "high"), ("robotics", "arm", "urgent"), ("personal", "tent", "high")), start=3
        ):
            path: str = os.path.join(self.folder, space, "topics", slug + ".md")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as file:
                file.write(
                    f"---\nid: {number}\ntitle: {slug}\npriority: {priority}\ncreated: 2026-01-0{number}\n---\n"
                    "\n## Abstract\n\nx\n\n## Entries\n"
                )
        shown = self.client.post(url, json={"token": "test-token"}).get_json()
        self.assertEqual("OL Musings (4)", shown["title"])
        self.assertEqual(
            ["\u25b2 [U] arm", "\u25a0 [H] printer", "\u25cf [H] tent", "\u25cf boats",
             "\u25cfPersonal \u25a0Work \u25b2Robotics"],
            shown["card"].split("\n"),
        )
        self.assertEqual(401, self.client.post(url, json={"token": "wrong"}).status_code)

    def test_widget_says_how_many_it_leaves_out(self) -> None:
        topics: str = os.path.join(self.folder, "personal", "topics")
        for number in range(10, 20):
            with open(os.path.join(topics, f"m{number}.md"), "w", encoding="utf-8") as file:
                file.write(f"---\nid: {number}\ntitle: {'\u00e9' * 100}\n---\n\n## Abstract\n\nx\n\n## Entries\n")
        shown = self.client.post("/api/v1/widget/musings", json={"token": "test-token"}).get_json()
        self.assertEqual("OL Musings (7 of 11)", shown["title"])
        for size in ("card", "expanded"):
            self.assertEqual(8, len(shown[size].split("\n")))
            self.assertLessEqual(len(shown[size].encode("utf-8")), 512)

    def test_marks_and_changes_what_is_in_progress(self) -> None:
        path: str = os.path.join(self.folder, "personal", "topics", "boats.md")
        with open(path, encoding="utf-8") as file:
            text: str = file.read()
        with open(path, "w", encoding="utf-8") as file:
            file.write(text.replace("id: 1\n", "id: 1\nstarted: 2026-12-31T10:00:00\n"))
        self.assertEqual("2026-12-31T10:00:00", self.client.get("/api/v1/musings/1", headers=AUTH).get_json()["started"])
        shown = self.client.post("/api/v1/widget/musings", json={"token": "test-token"}).get_json()
        self.assertEqual("\u25cf [WIP] boats", shown["card"].split("\n")[0])
        self.client.patch("/api/v1/musings/1", json={"started": False}, headers=AUTH)
        self.assertEqual({"started": False}, FakeAgent.calls[-1][2])

    def test_reads_one_by_number(self) -> None:
        found = self.client.get("/api/v1/musings/2", headers=AUTH).get_json()
        self.assertEqual(("desks", "work", "words"), (found["title"], found["space"], found["entries"][0]["words"]))
        self.assertEqual(404, self.client.get("/api/v1/musings/9", headers=AUTH).status_code)

    def test_hands_changes_to_the_agent(self) -> None:
        self.client.post("/api/v1/musings", json={"space": "work", "text": "new", "x": 1}, headers=AUTH)
        self.client.post("/api/v1/musings/1/context", json={"text": "more"}, headers=AUTH)
        self.client.patch("/api/v1/musings/1", json={"completed": True}, headers=AUTH)
        bearer: str = f"Bearer {AGENT_TOKEN}"
        self.assertEqual(
            [
                ("POST", "/local/musings", {"space": "work", "text": "new"}, bearer, None),
                ("POST", "/local/musings/1/context", {"text": "more"}, bearer, None),
                ("PATCH", "/local/musings/1", {"completed": True}, bearer, None),
            ],
            FakeAgent.calls,
        )

    def test_passes_the_agents_answer_back(self) -> None:
        FakeAgent.answer = (404, {"error": "there is no musing with that id"})
        reply = self.client.patch("/api/v1/musings/9", json={"completed": True}, headers=AUTH)
        self.assertEqual((404, FakeAgent.answer[1]), (reply.status_code, reply.get_json()))

    def test_an_agent_refusal_is_not_the_callers_fault(self) -> None:
        FakeAgent.answer = (401, {"error": "unauthorized"})
        reply = self.client.post("/api/v1/musings/1/context", json={"text": "more"}, headers=AUTH)
        self.assertEqual(503, reply.status_code)

    def test_read_only_without_the_agents_token(self) -> None:
        for token_file in ("", self.token_file + ".missing"):
            self._configure(token_file)
            reply = self.client.post("/api/v1/musings", json={"space": "work", "text": "new"}, headers=AUTH)
            self.assertEqual(503, reply.status_code)
            self.assertEqual([1], self._ids("/api/v1/musings"))
        self.assertEqual([], FakeAgent.calls)


if __name__ == "__main__":
    unittest.main()
