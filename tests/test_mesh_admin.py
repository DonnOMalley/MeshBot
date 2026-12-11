"""Tests for the mesh admin login (/mesh-admin/login) and purging a node."""
from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock

from meshtastic import channel_pb2

from common.node_database import NodeDatabase
from web.web_server import WebServer

MESH_USER: str = "meshop"
MESH_PASSWORD: str = "mesh only"
ADMIN_USER: str = "donn"
ADMIN_PASSWORD: str = "admin only"
BOT_ID: str = "!0000abcd"
NODE_ID: str = "!deadbeef"
NODE_NUM: int = 0xDEADBEEF
PURGE_URL: str = f"/api/mesh-admin/nodes/{NODE_ID}/purge"
HEADERS: dict[str, str] = {"X-MeshBot-Mesh": "1"}


class MeshAdminTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir: str = tempfile.mkdtemp()
        self.config_path: str = os.path.join(self.dir, "meshbot.config")
        self._write_config(mesh=True)
        self.node_db: NodeDatabase = NodeDatabase(data_dir=self.dir)
        self.node_db.upsert(NODE_ID, "Old Node", "OLD")
        self.node_db.upsert(BOT_ID, "Bot", "BOT")
        self.iface: MagicMock = MagicMock()
        self.iface.getMyNodeInfo.return_value = {"user": {"id": BOT_ID}}
        self.iface.nodes = {NODE_ID: {"num": NODE_NUM}}
        self.iface.nodesByNum = {NODE_NUM: {"num": NODE_NUM}}
        channel = channel_pb2.Channel()
        channel.settings.name = "Test"
        self.server = WebServer(
            node_db=self.node_db, iface=self.iface, channel=channel, config=MagicMock(),
            bot_name="TestBot", tile_cache=MagicMock(), data_dir=self.dir,
            passphrase="test-passphrase", config_file=self.config_path,
        )
        self.client = self.server._app.test_client()

    def tearDown(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def _write_config(self, mesh: bool) -> None:
        mesh_user: str = MESH_USER if mesh else ""
        with open(self.config_path, "w", encoding="utf-8") as f:
            f.write(
                f"[meshbot]\nbot_name = TestBot\nAdminUsername = {ADMIN_USER}\nAdminPassword = {ADMIN_PASSWORD}\n"
                f"MeshAdminUsername = {mesh_user}\nMeshAdminPassword = {MESH_PASSWORD}\n"
            )

    def _mesh_sign_in(self, password: str = MESH_PASSWORD):
        return self.client.post("/mesh-admin/login", data={"username": MESH_USER, "password": password})

    def _ids(self) -> set[str]:
        return {n.node_id for n in self.node_db.nodes}

    def test_signed_out_cannot_purge(self) -> None:
        res = self.client.post(PURGE_URL, headers=HEADERS)
        self.assertEqual(res.status_code, 403)
        self.assertTrue(res.get_json()["auth_required"])
        self.assertIn(NODE_ID, self._ids())
        self.iface.localNode.removeNode.assert_not_called()

    def test_menu_and_nodes_page(self) -> None:
        html: str = self.client.get("/nodes").get_data(as_text=True)
        self.assertIn('href="/mesh-admin/login"', html)
        self.assertNotIn('class="purge-col"', html)
        self.assertEqual(self._mesh_sign_in().headers["Location"], "/nodes")
        html = self.client.get("/nodes").get_data(as_text=True)
        self.assertIn('href="/mesh-admin/logout"', html)
        self.assertIn('class="purge-col"', html)
        self.assertIn("window.MESH_ADMIN = true", html)
        # Mesh admin opens no Administration pages.
        self.assertEqual(self.client.get("/admin").status_code, 302)

    def test_wrong_password(self) -> None:
        res = self._mesh_sign_in("nope")
        self.assertEqual(res.status_code, 401)
        self.assertEqual(self.client.post(PURGE_URL, headers=HEADERS).status_code, 403)

    def test_purge(self) -> None:
        self._mesh_sign_in()
        res = self.client.post(PURGE_URL, headers=HEADERS)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["radio"], "sent")
        self.assertNotIn(NODE_ID, self._ids())
        self.iface.localNode.removeNode.assert_called_once_with(NODE_NUM)
        self.assertNotIn(NODE_ID, self.iface.nodes)
        self.assertNotIn(NODE_NUM, self.iface.nodesByNum)
        # Saved to disk right away.
        self.assertNotIn(NODE_ID, {n.node_id for n in NodeDatabase(data_dir=self.dir).nodes})
        # A second purge finds nothing.
        self.assertEqual(self.client.post(PURGE_URL, headers=HEADERS).status_code, 404)

    def test_purge_needs_page_header(self) -> None:
        self._mesh_sign_in()
        self.assertEqual(self.client.post(PURGE_URL).status_code, 403)
        self.assertIn(NODE_ID, self._ids())

    def test_bot_node_refused(self) -> None:
        self._mesh_sign_in()
        res = self.client.post(f"/api/mesh-admin/nodes/{BOT_ID}/purge", headers=HEADERS)
        self.assertEqual(res.status_code, 400)
        self.assertIn(BOT_ID, self._ids())

    def test_unknown_bot_identity_refused(self) -> None:
        self._mesh_sign_in()
        self.iface.getMyNodeInfo.return_value = None
        self.iface.myInfo = None
        res = self.client.post(PURGE_URL, headers=HEADERS)
        self.assertEqual(res.status_code, 503)
        self.assertIn(NODE_ID, self._ids())
        self.iface.localNode.removeNode.assert_not_called()

    def test_bot_identity_from_node_number(self) -> None:
        self._mesh_sign_in()
        self.iface.getMyNodeInfo.return_value = None
        self.iface.myInfo.my_node_num = 0xABCD
        res = self.client.post(f"/api/mesh-admin/nodes/{BOT_ID}/purge", headers=HEADERS)
        self.assertEqual(res.status_code, 400)
        self.assertIn(BOT_ID, self._ids())

    def test_radio_failure_still_purges_list(self) -> None:
        self._mesh_sign_in()
        self.iface.localNode.removeNode.side_effect = RuntimeError("radio gone")
        res = self.client.post(PURGE_URL, headers=HEADERS)
        self.assertEqual(res.status_code, 200)
        self.assertIn("radio gone", res.get_json()["radio"])
        self.assertNotIn(NODE_ID, self._ids())

    def test_site_admin_is_mesh_admin(self) -> None:
        self.client.post("/admin/login", data={"username": ADMIN_USER, "password": ADMIN_PASSWORD})
        self.assertEqual(self.client.post(PURGE_URL, headers=HEADERS).status_code, 200)

    def test_config_change_signs_out(self) -> None:
        self._mesh_sign_in()
        self._write_config(mesh=False)
        res = self.client.post(PURGE_URL, headers=HEADERS)
        self.assertEqual(res.status_code, 403)
        self.assertTrue(res.get_json()["auth_required"])
        html: str = self.client.get("/mesh-admin/login").get_data(as_text=True)
        self.assertIn("MeshAdminUsername", html)


if __name__ == "__main__":
    unittest.main()
