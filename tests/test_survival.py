from __future__ import annotations
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock

from meshtastic import channel_pb2

from common.constants import _MESH_MAX_MESSAGE_CHARS
from common.survival_tips import SurvivalTips
from web.web_server import WebServer


class SurvivalTipsTests(unittest.TestCase):
    """The tips file, the ``!tips`` reply and the dashboard page."""

    # region Public Functions
    def test_every_tip_fits_one_message_and_has_a_source(self) -> None:
        """Each tip names a known source, and manuals carry a page number."""
        tips: SurvivalTips = SurvivalTips()
        self.assertTrue(tips.topics())
        for topic in tips.topics():
            for tip in topic["tips"]:
                source: dict | None = tips.source(tip["source"])
                self.assertIsNotNone(source)
                self.assertEqual(bool(source["file"]), bool(tip["page"]))
                reply: str = f"{topic['title']}: {tip['text']} ({source['short']} p.{tip['page']})"
                self.assertLessEqual(len(reply), _MESH_MAX_MESSAGE_CHARS)

    def test_reply_gives_a_tip_or_the_topics(self) -> None:
        """A known topic gives a tip; anything else lists the topics."""
        tips: SurvivalTips = SurvivalTips()
        self.assertTrue(tips.reply(" WATER ").startswith("Water: "))
        self.assertIn("water", tips.reply(""))
        self.assertIn("water", tips.reply("nonsense"))

    def test_missing_file_is_reported(self) -> None:
        """A missing tips file does not stop the bot."""
        self.assertIn("not available", SurvivalTips("/nonexistent/tips.json").reply("water"))

    def test_page_and_manual_links(self) -> None:
        """The page links to manual pages; a missing manual redirects online."""
        folder: str = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        channel: channel_pb2.Channel = channel_pb2.Channel()
        channel.settings.name = "Test"
        server: WebServer = WebServer(node_db=MagicMock(), iface=MagicMock(), channel=channel, config=MagicMock(), bot_name="TestBot", tile_cache=MagicMock(), data_dir=folder)
        client = server._app.test_client()
        page = client.get("/survival")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"/survival/manual/army#page=", page.data)
        self.assertEqual(client.get("/survival/manual/army").status_code, 302)
        self.assertEqual(client.get("/survival/manual/nope").status_code, 404)
    # endregion Public Functions
