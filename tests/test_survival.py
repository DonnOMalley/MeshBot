from __future__ import annotations
import os
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from meshtastic import channel_pb2

from commands.user_commands import UserCommands
from common.constants import CMD_TIPS, _MESH_MAX_MESSAGE_CHARS, _PACKET_KEY_DECODED, _PACKET_KEY_WEB_RESPONSES
from common.meshtastic_helper import MeshtasticHelper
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
                self.assertLessEqual(len(reply.encode("utf-8")), _MESH_MAX_MESSAGE_CHARS)

    def test_reply_gives_a_tip_or_the_topics(self) -> None:
        """A known topic gives a tip; anything else lists the topics."""
        tips: SurvivalTips = SurvivalTips()
        self.assertTrue(tips.reply(" WATER ").startswith("Water: "))
        self.assertIn("water", tips.reply(""))
        self.assertIn("water", tips.reply("nonsense"))

    def test_missing_file_is_reported(self) -> None:
        """A missing tips file does not stop the bot."""
        self.assertIn("not available", SurvivalTips("/nonexistent/tips.json").reply("water"))

    def test_malformed_file_is_reported(self) -> None:
        """Valid JSON of the wrong shape does not stop the bot."""
        folder: str = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path: str = os.path.join(folder, "tips.json")
        for content in ("[]", "null", "{}"):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(content)
            self.assertIn("not available", SurvivalTips(path).reply("water"))

    def test_command_answers_web_and_radio(self) -> None:
        """``!tips`` is registered, fills web replies and DMs radio senders."""
        folder: str = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        commands: UserCommands = UserCommands(iface=MagicMock(), config=MagicMock(), channel=channel_pb2.Channel(), data_dir=folder)
        handler = commands.get_commands()[CMD_TIPS]
        packet: dict = {_PACKET_KEY_DECODED: {}}
        with patch.object(MeshtasticHelper, "is_web_user_packet", return_value=True):
            handler("!abcd1234", "water", packet)
        self.assertTrue(packet[_PACKET_KEY_DECODED][_PACKET_KEY_WEB_RESPONSES][0].startswith("Water: "))
        with patch.object(MeshtasticHelper, "is_web_user_packet", return_value=False), patch.object(MeshtasticHelper, "get_message_destination_id", return_value="!abcd1234"), patch.object(MeshtasticHelper, "send_text_message") as send:
            handler("!abcd1234", "fire", {})
        self.assertEqual(send.call_args.kwargs["destinationId"], "!abcd1234")
        self.assertTrue(send.call_args.kwargs["message"].startswith("Fire: "))

    def test_page_and_manual_links(self) -> None:
        """The page links to manual pages; a missing manual redirects online."""
        folder: str = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        channel: channel_pb2.Channel = channel_pb2.Channel()
        channel.settings.name = "Test"
        server: WebServer = WebServer(node_db=MagicMock(), iface=MagicMock(), channel=channel, config=MagicMock(), bot_name="TestBot", tile_cache=MagicMock(), data_dir=folder, config_file=os.path.join(folder, "meshbot.config"))
        client = server._app.test_client()
        page = client.get("/survival")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"/survival/manual/army#page=", page.data)
        self.assertIn(b'<option value="water">Water</option>', client.get("/dm").data)
        self.assertEqual(client.get("/survival/manual/army").status_code, 302)
        self.assertEqual(client.get("/survival/manual/nope").status_code, 404)
        os.makedirs(os.path.join(folder, "survival"))
        with open(os.path.join(folder, "survival", SurvivalTips().source("army")["file"]), "wb") as handle:
            handle.write(b"%PDF-local")
        local = client.get("/survival/manual/army")
        self.assertEqual((local.status_code, local.data), (200, b"%PDF-local"))
        local.close()
    # endregion Public Functions
