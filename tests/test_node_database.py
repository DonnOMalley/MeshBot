"""Tests for NodeDatabase: roles and hardware models are always stored as text."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest

from common.node_database import NodeDatabase, NodeRecord

NODE_ID: str = "!89eac666"
UNKNOWN_MODEL: int = 129  # a hardware model number the radio library has no name for


class NodeDatabaseTextFieldTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir: str = tempfile.mkdtemp()

    def tearDown(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_as_text(self) -> None:
        self.assertEqual(NodeRecord.as_text(UNKNOWN_MODEL), "129")
        self.assertEqual(NodeRecord.as_text("RAK4631"), "RAK4631")
        self.assertEqual(NodeRecord.as_text(None), "")

    def test_upsert_numeric_model_and_role(self) -> None:
        db: NodeDatabase = NodeDatabase(data_dir=self.dir)
        db.upsert(NODE_ID, "Onyx Base", "ONX2", role=12, hardware_model=UNKNOWN_MODEL)
        record: NodeRecord = db.nodes[0]
        self.assertEqual((record.role, record.hardware_model), ("12", "129"))
        self.assertEqual(record.to_dict()["hardware_model"], "129")

    def test_same_number_again_is_no_change(self) -> None:
        db: NodeDatabase = NodeDatabase(data_dir=self.dir)
        db.upsert(NODE_ID, "Onyx Base", "ONX2", hardware_model=UNKNOWN_MODEL)
        db.flush()
        db.upsert(NODE_ID, hardware_model=UNKNOWN_MODEL, refresh_last_seen=False)
        self.assertFalse(db._dirty)

    def test_old_file_with_numbers_loads_as_text(self) -> None:
        records: list[dict] = [{
            "node_id": NODE_ID, "long_name": "Onyx Base", "short_name": "ONX2",
            "last_seen": "2026-12-10T15:01:53+00:00", "role": "CLIENT_BASE", "hardware_model": UNKNOWN_MODEL,
        }]
        with open(os.path.join(self.dir, "nodes.json"), "w", encoding="utf-8") as f:
            json.dump(records, f)
        db: NodeDatabase = NodeDatabase(data_dir=self.dir, retention_days=100000)
        self.assertEqual(db.nodes[0].hardware_model, "129")


if __name__ == "__main__":
    unittest.main()
