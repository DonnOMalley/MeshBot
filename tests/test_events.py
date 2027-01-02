"""Tests for the Events page: the event store (encrypted event JSON, plain images and EXIF) and its web API.

Run from the repo root:  .venv/bin/python -m unittest discover -s tests -v
"""
from __future__ import annotations

import io
import json
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from unittest.mock import MagicMock, patch

from cryptography.fernet import Fernet
from flask.testing import FlaskClient
from meshtastic import channel_pb2

from common.constants import _EVENTS_ERR_WRITE_HEADER, _EVENTS_FILE, _EVENTS_HISTORY_FILE, _EVENTS_SUBDIR
from web.web_server import WebServer  # first: it reloads web.event_store on import
from web.event_store import EventStore, EventStoreError, build_ics, occurrences

PNG: bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG: bytes = b"\xff\xd8\xff\xe0" + b"\x00" * 64


def _iso(delta_hours: float) -> str:
    return EventStore.format_time(datetime.now(timezone.utc) + timedelta(hours=delta_hours))


def _fields(**overrides) -> dict:
    base: dict = {
        "name": "Mesh Meetup",
        "description": "Bring radios. Details at https://example.com/meetup.",
        "start": _iso(24),
        "end": _iso(26),
        "location_type": "physical",
        "location_address": "1 Main St, Dayton, OH",
        "location_link": "",
        "website": "https://example.com",
        "contact_name": "Pat",
        "contact_signal": "pat.01",
        "contact_phone": "(937) 555-0100",
        "contact_phone_texts": "1",
    }
    base.update(overrides)
    return base


class EventStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir: str = tempfile.mkdtemp()
        self.key: bytes = Fernet.generate_key()
        self.store: EventStore = EventStore(self.dir, self.key)

    def tearDown(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def _create(self, **overrides) -> dict:
        clean, errors = EventStore.validate(_fields(**overrides))
        self.assertEqual(errors, {})
        return self.store.create(clean)

    # ── validation ──
    def test_valid_fields_are_normalised(self) -> None:
        clean, errors = EventStore.validate(_fields(start="2026-12-01T18:00:00.000Z", end="2026-12-01T20:00:00-05:00"))
        self.assertEqual(errors, {})
        self.assertEqual(clean["start"], "2026-12-01T18:00:00Z")
        self.assertEqual(clean["end"], "2026-12-02T01:00:00Z")
        self.assertEqual(clean["location"], {"type": "physical", "address": "1 Main St, Dayton, OH", "link": ""})
        self.assertTrue(clean["contact"]["phone_texts"])

    def test_required_fields(self) -> None:
        _, errors = EventStore.validate({})
        self.assertEqual(set(errors), {"name", "start", "end", "location_type"})

    def test_end_before_start_rejected(self) -> None:
        _, errors = EventStore.validate(_fields(start=_iso(5), end=_iso(4)))
        self.assertIn("end", errors)

    def test_non_http_links_rejected(self) -> None:
        _, errors = EventStore.validate(_fields(website="javascript:alert(1)"))
        self.assertIn("website", errors)
        _, errors = EventStore.validate(_fields(location_type="online", location_link="ftp://x"))
        self.assertIn("location_link", errors)

    def test_online_requires_link_and_physical_requires_address(self) -> None:
        _, errors = EventStore.validate(_fields(location_type="online"))
        self.assertIn("location_link", errors)
        _, errors = EventStore.validate(_fields(location_address=""))
        self.assertIn("location_address", errors)
        clean, errors = EventStore.validate(_fields(location_type="online", location_link="https://meet.example/x"))
        self.assertEqual(errors, {})
        self.assertEqual(clean["location"]["address"], "")

    def test_phone_validation_and_text_flag(self) -> None:
        _, errors = EventStore.validate(_fields(contact_phone="call me"))
        self.assertIn("contact_phone", errors)
        clean, _ = EventStore.validate(_fields(contact_phone="", contact_phone_texts="1"))
        self.assertFalse(clean["contact"]["phone_texts"])

    # ── persistence ──
    def test_create_get_update_delete(self) -> None:
        ev: dict = self._create()
        self.assertTrue(EventStore.is_valid_id(ev["id"]))
        self.assertEqual(ev["status"], "upcoming")
        self.assertEqual(self.store.get(ev["id"])["name"], "Mesh Meetup")

        clean, _ = EventStore.validate(_fields(name="Renamed"))
        updated: dict = self.store.update(ev["id"], clean)
        self.assertEqual(updated["name"], "Renamed")
        self.assertEqual(updated["id"], ev["id"])
        self.assertEqual(updated["created_at"], ev["created_at"])

        self.assertTrue(self.store.delete(ev["id"]))
        self.assertIsNone(self.store.get(ev["id"]))
        self.assertFalse(self.store.delete(ev["id"]))

    def test_files_are_encrypted_at_rest(self) -> None:
        self._create()
        with open(os.path.join(self.dir, _EVENTS_FILE), encoding="utf-8") as f:
            raw: str = f.read()
        self.assertNotIn("Mesh Meetup", raw)
        data: list = json.loads(Fernet(self.key).decrypt(raw.encode()).decode())
        self.assertEqual(data[0]["name"], "Mesh Meetup")
        self.assertNotIn("status", data[0])

    def test_plain_store_without_key(self) -> None:
        plain: EventStore = EventStore(self.dir, None)
        clean, _ = EventStore.validate(_fields())
        plain.create(clean)
        with open(os.path.join(self.dir, _EVENTS_FILE), encoding="utf-8") as f:
            self.assertEqual(json.load(f)[0]["name"], "Mesh Meetup")
        # Turning encryption on later still reads the plain file.
        self.assertEqual(len(EventStore(self.dir, self.key).list_events()), 1)

    def test_ended_events_move_to_history_and_back(self) -> None:
        past: dict = self._create(name="Old", start=_iso(-5), end=_iso(-3))
        self._create(name="Soon")
        active: dict = self._create(name="Now", start=_iso(-1), end=_iso(1))
        statuses: dict = {e["name"]: e["status"] for e in self.store.list_events()}
        self.assertEqual(statuses, {"Old": "past", "Soon": "upcoming", "Now": "active"})

        def names(filename: str) -> set:
            with open(os.path.join(self.dir, filename), encoding="utf-8") as f:
                return {e["name"] for e in json.loads(Fernet(self.key).decrypt(f.read().encode()))}

        self.assertEqual(names(_EVENTS_FILE), {"Soon", "Now"})
        self.assertEqual(names(_EVENTS_HISTORY_FILE), {"Old"})

        # The active event ends: the next read archives it.
        later: datetime = datetime.now(timezone.utc) + timedelta(hours=2)
        self.store.list_events(now=later)
        self.assertEqual(names(_EVENTS_HISTORY_FILE), {"Old", "Now"})

        # Editing a past event into the future moves it back.
        clean, _ = EventStore.validate(_fields(name="Old", start=_iso(48), end=_iso(50)))
        self.store.update(past["id"], clean)
        self.assertIn("Old", names(_EVENTS_FILE))
        self.assertNotIn("Old", names(_EVENTS_HISTORY_FILE))
        self.assertEqual(self.store.get(active["id"])["status"], "active")

    def test_wrong_key_refuses_and_never_overwrites(self) -> None:
        self._create()
        path: str = os.path.join(self.dir, _EVENTS_FILE)
        with open(path, encoding="utf-8") as f:
            before: str = f.read()
        wrong: EventStore = EventStore(self.dir, Fernet.generate_key())
        with self.assertRaises(EventStoreError):
            wrong.list_events()
        clean, _ = EventStore.validate(_fields())
        with self.assertRaises(EventStoreError):
            wrong.create(clean)
        with open(path, encoding="utf-8") as f:
            self.assertEqual(f.read(), before)

    def test_images_stored_plain_and_paths_validated(self) -> None:
        ev: dict = self._create()
        self.store.save_cover(ev["id"], PNG, JPEG)
        folder: str = os.path.join(self.dir, "images", ev["id"])
        # Even with a key, images are written exactly as uploaded.
        self.assertEqual(sorted(os.listdir(folder)), ["cover.png", "cover_thumb.jpg"])
        with open(os.path.join(folder, "cover.png"), "rb") as f:
            self.assertEqual(f.read(), PNG)
        with open(os.path.join(folder, "cover_thumb.jpg"), "rb") as f:
            self.assertEqual(f.read(), JPEG)
        self.assertEqual(self.store.read_image(ev["id"], "cover"), PNG)
        self.assertEqual(self.store.read_image(ev["id"], "cover_thumb"), JPEG)
        self.assertIsNone(self.store.read_image(ev["id"], "../../salt"))
        self.assertIsNone(self.store.read_image("../x", "cover"))
        with self.assertRaises(ValueError):
            self.store.save_image("../evil", "cover", PNG)
        with self.assertRaises(ValueError):
            self.store.save_image(ev["id"], "cover", b"not an image")
        self.store.delete(ev["id"])
        self.assertFalse(os.path.exists(folder))

    def test_image_type_change_replaces_old_file(self) -> None:
        ev: dict = self._create()
        self.store.save_cover(ev["id"], PNG, JPEG)
        self.store.save_cover(ev["id"], JPEG, PNG)
        folder: str = os.path.join(self.dir, "images", ev["id"])
        self.assertEqual(sorted(os.listdir(folder)), ["cover.jpg", "cover_thumb.png"])
        self.assertEqual(self.store.read_image(ev["id"], "cover"), JPEG)
        self.store.remove_cover(ev["id"])
        self.assertEqual(os.listdir(folder), [])

    def test_images_same_with_or_without_key(self) -> None:
        plain: EventStore = EventStore(self.dir, None)
        ev: dict = self._create()
        plain.save_cover(ev["id"], PNG, JPEG)
        path: str = os.path.join(self.dir, "images", ev["id"], "cover.png")
        with open(path, "rb") as f:
            self.assertEqual(f.read(), PNG)
        self.assertEqual(plain.read_image(ev["id"], "cover_thumb"), JPEG)
        self.assertEqual(self.store.read_image(ev["id"], "cover"), PNG)
        # A participant photo saved with a key is plain on disk and readable without one.
        photo: dict = self.store.add_photo(ev["id"], "Sam", JPEG, PNG)
        with open(os.path.join(self.dir, "images", ev["id"], photo["id"] + ".jpg"), "rb") as f:
            self.assertEqual(f.read(), JPEG)
        self.assertEqual(plain.read_image(ev["id"], photo["id"] + "_thumb"), PNG)

    def test_non_image_file_is_not_served(self) -> None:
        ev: dict = self._create()
        folder: str = os.path.join(self.dir, "images", ev["id"])
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "cover.png"), "wb") as f:
            f.write(b"not really a png")
        with open(os.path.join(folder, "cover.jpg.enc"), "wb") as f:
            f.write(Fernet(self.key).encrypt(JPEG))
        self.assertIsNone(self.store.read_image(ev["id"], "cover"), "no decrypting, no non-images")

    def test_add_photo(self) -> None:
        ev: dict = self._create(start=_iso(-1), end=_iso(1))
        photo: dict = self.store.add_photo(ev["id"], "  Sam  ", JPEG, JPEG)
        self.assertEqual(photo["uploader"], "Sam")
        self.assertEqual(self.store.get(ev["id"])["photos"], [photo])
        self.assertEqual(self.store.read_image(ev["id"], photo["id"] + "_thumb"), JPEG)
        self.assertIsNone(self.store.add_photo("0" * 16, "x", JPEG, JPEG))

    def test_clean_exif(self) -> None:
        self.assertEqual(EventStore.clean_exif(None), {})
        self.assertEqual(EventStore.clean_exif("not json"), {})
        self.assertEqual(EventStore.clean_exif("[1, 2]"), {})
        self.assertEqual(EventStore.clean_exif("x" * (64 * 1024 + 1)), {})
        cleaned: dict = EventStore.clean_exif(json.dumps({
            "Make": " Canon ", "ISO": 400, "Exposure": 0.5, "Flag": True, "Nested": {"a": 1},
            "": "blank", "Empty": "  ", "GPSLongitude": "-84.1", "Long": "v" * 600, "K" * 80: "x",
        }))
        self.assertEqual(cleaned["Make"], "Canon")
        self.assertEqual((cleaned["ISO"], cleaned["Exposure"]), ("400", "0.5"))
        self.assertEqual(len(cleaned["Long"]), 500)
        self.assertIn("K" * 64, cleaned)
        for dropped in ("Flag", "Nested", "", "Empty", "GPSLongitude"):
            self.assertNotIn(dropped, cleaned)
        many: dict = EventStore.clean_exif(json.dumps({f"T{i}": "v" for i in range(400)}))
        self.assertEqual(len(many), 250)

    def test_large_exif_survives_round_trip(self) -> None:
        # Fits the upload limit as compact JSON; must not be lost on readback.
        big: dict = {f"T{i}": "v" * 493 for i in range(130)}
        raw: str = json.dumps(big, separators=(",", ":"))
        self.assertLessEqual(len(raw), 64 * 1024)
        cleaned: dict = EventStore.clean_exif(raw)
        self.assertEqual(cleaned, big)
        ev: dict = self._create(start=_iso(-1), end=_iso(1))
        photo: dict = self.store.add_photo(ev["id"], "Sam", JPEG, JPEG, cleaned)
        self.assertEqual(self.store.read_photo_exif(ev["id"], photo["id"]), big)
        # Too much to store: tags are kept until the stored form hits the limit.
        huge: dict = EventStore.clean_exif(json.dumps({f"T{i}": "v" * 499 for i in range(140)}, separators=(",", ":")), limit_input=False)
        self.assertLess(len(huge), 140)
        self.assertLessEqual(len(EventStore.serialize_exif(huge)), 64 * 1024)
        self.assertEqual(EventStore.clean_exif(EventStore.serialize_exif(huge)), huge)
        # The limit is in UTF-8 bytes, so multi-byte text can't blow past it.
        emoji: dict = EventStore.clean_exif(json.dumps({f"T{i}": "\U0001F600" * 493 for i in range(130)}, ensure_ascii=False, separators=(",", ":")), limit_input=False)
        self.assertGreater(len(emoji), 0)
        self.assertLessEqual(len(EventStore.serialize_exif(emoji).encode("utf-8")), 64 * 1024)
        self.assertEqual(EventStore.clean_exif(EventStore.serialize_exif(emoji)), emoji)
        over: str = json.dumps({f"T{i}": "\u00e9" * 400 for i in range(100)}, ensure_ascii=False)
        self.assertLess(len(over), 64 * 1024)
        self.assertGreater(len(over.encode("utf-8")), 64 * 1024)
        self.assertEqual(EventStore.clean_exif(over), {}, "upload limit is in bytes too")

    def test_photo_exif_round_trip(self) -> None:
        ev: dict = self._create(start=_iso(-1), end=_iso(1))
        photo: dict = self.store.add_photo(ev["id"], "Sam", JPEG, JPEG, {"Model": "Pixel 9"})
        self.assertEqual(self.store.read_photo_exif(ev["id"], photo["id"]), {"Model": "Pixel 9"})
        self.assertNotIn("exif", self.store.get(ev["id"])["photos"][0])
        self.assertEqual(self.store.read_photo_exif(ev["id"], "../x"), {})
        # Saved as plain JSON even with a key, so it reads the same with or without one.
        folder: str = os.path.join(self.dir, "images", ev["id"])
        with open(os.path.join(folder, photo["id"] + "_exif.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"Model": "Pixel 9"})
        self.assertFalse(os.path.exists(os.path.join(folder, photo["id"] + "_exif.json.enc")))
        self.assertEqual(EventStore(self.dir, None).read_photo_exif(ev["id"], photo["id"]), {"Model": "Pixel 9"})

    def test_legacy_encrypted_exif_is_ignored(self) -> None:
        # Old <photo id>_exif.json.enc files are no longer read.
        ev: dict = self._create(start=_iso(-1), end=_iso(1))
        photo: dict = self.store.add_photo(ev["id"], "Sam", JPEG, JPEG)
        with open(os.path.join(self.dir, "images", ev["id"], photo["id"] + "_exif.json.enc"), "wb") as f:
            f.write(Fernet(self.key).encrypt(b'{"Make":"Canon"}'))
        self.assertEqual(self.store.read_photo_exif(ev["id"], photo["id"]), {})

    def test_detect_image_type(self) -> None:
        self.assertEqual(EventStore.detect_image_type(PNG), "image/png")
        self.assertEqual(EventStore.detect_image_type(JPEG), "image/jpeg")
        self.assertEqual(EventStore.detect_image_type(b"GIF89a..."), "image/gif")
        self.assertEqual(EventStore.detect_image_type(b"RIFF\x00\x00\x00\x00WEBPVP8 "), "image/webp")
        self.assertIsNone(EventStore.detect_image_type(b"<svg onload=alert(1)>"))


class _EventsPageClient(FlaskClient):
    """A test client that sends the header the Events page adds to every change."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.environ_base["HTTP_X_MESHBOT_EVENTS"] = "1"


class _EventsServerCase(unittest.TestCase):
    """Shared setup: a web server on a temp data dir, signed in as an admin.

    ``_visitor()`` is another Selbtoria member: one who added none of the events.
    """

    def _write_config(self, sso: bool = True) -> None:
        with open(self.config_path, "w", encoding="utf-8") as f:
            f.write("[meshbot]\nbot_name = TestBot\n")
            if sso:
                f.write("MeshBotOidcClientId = meshbot-client\nMeshBotOidcClientSecret = s3cret\n")
            else:
                f.write("MeshBotOidcClientId =\n")

    def _client_for(self, subject: str, admin: bool = False, selbtoria: bool = True, name: str = "Sam"):
        """A browser signed in to MeshBot through Pocket ID."""
        client = self.server._app.test_client()
        with client.session_transaction() as stored:
            stored[self.server._meshbot_app.session_key] = {
                "client": self.server._pocket_id_fingerprint(("meshbot-client", "s3cret")),
                "expires": time.time() + 600,
                "name": name,
                "subject": subject,
                "full_access": admin,
                "omalley_land": False,
                "selbtoria": selbtoria,
            }
        return client

    def setUp(self) -> None:
        self.dir: str = tempfile.mkdtemp()
        self.config_path: str = os.path.join(self.dir, "meshbot.config")
        self._write_config()
        channel = channel_pb2.Channel()
        channel.settings.name = "Test"
        channel.index = 1
        self.server: WebServer = WebServer(
            node_db=MagicMock(),
            iface=MagicMock(),
            channel=channel,
            config=MagicMock(),
            bot_name="TestBot",
            tile_cache=MagicMock(),
            data_dir=self.dir,
            passphrase="test-passphrase",
            config_file=self.config_path,
        )
        self.server._app.test_client_class = _EventsPageClient
        self.client = self._client_for("admin-id", admin=True, name="Donn")

    def tearDown(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def _post(self, url: str, fields: dict, files: dict | None = None, method: str = "post"):
        data: dict = dict(fields)
        for name, content in (files or {}).items():
            data[name] = [(io.BytesIO(c), f"{name}{i}.jpg") for i, c in enumerate(content)] if isinstance(content, list) else (io.BytesIO(content), f"{name}.jpg")
        return getattr(self.client, method)(url, data=data, content_type="multipart/form-data")

    def _visitor(self):
        return self._client_for("other-member-id", name="Vic")


class EventsApiTests(_EventsServerCase):
    def test_page_and_menu_link(self) -> None:
        html: str = self.client.get("/events").get_data(as_text=True)
        self.assertIn('src="/static/events.js"', html)
        self.assertIn("nav-link active", html)
        history_at: int = html.index('href="/history"')
        events_at: int = html.index('href="/events"')
        self.assertGreater(events_at, history_at)
        # The link right after History is Events.
        self.assertEqual(html.index("<a ", history_at + 1), html.rindex("<a ", 0, events_at))
        # Other pages show the link too.
        self.assertIn('href="/events"', self.client.get("/history").get_data(as_text=True))

    def test_default_image_served(self) -> None:
        res = self.client.get("/images/event%20default.svg")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"<svg", res.data)
        res.close()

    def test_create_with_image_and_serve_it(self) -> None:
        res = self._post("/api/events", _fields(), {"image": PNG, "image_thumb": JPEG})
        self.assertEqual(res.status_code, 201, res.get_json())
        ev: dict = res.get_json()
        self.assertTrue(ev["has_image"])
        img = self.client.get(f"/events/{ev['id']}/image/cover")
        self.assertEqual((img.status_code, img.mimetype, img.data), (200, "image/png", PNG))
        thumb = self.client.get(f"/events/{ev['id']}/image/cover_thumb")
        self.assertEqual((thumb.mimetype, thumb.data), ("image/jpeg", JPEG))
        listed: list = self.client.get("/api/events").get_json()["events"]
        self.assertEqual([e["id"] for e in listed], [ev["id"]])
        self.assertEqual(self.client.get(f"/api/events/{ev['id']}").get_json()["name"], "Mesh Meetup")

    def test_create_without_image_uses_default(self) -> None:
        ev: dict = self._post("/api/events", _fields()).get_json()
        self.assertFalse(ev["has_image"])
        self.assertEqual(self.client.get(f"/events/{ev['id']}/image/cover").status_code, 404)

    def test_create_invalid_returns_field_errors(self) -> None:
        res = self._post("/api/events", _fields(name="", website="javascript:alert(1)"))
        self.assertEqual(res.status_code, 400)
        self.assertEqual(set(res.get_json()["fields"]), {"name", "website"})
        self.assertEqual(self.client.get("/api/events").get_json()["events"], [])

    def test_photo_exif_stored_plain_and_served(self) -> None:
        ev: dict = self._post("/api/events", _fields(start=_iso(-1), end=_iso(1))).get_json()
        exif: str = json.dumps({"File name": "IMG_1.jpg", "Make": "Canon", "FNumber": "f/2.8", "GPSLatitude": "39.7", "gpsaltitude": "200"})
        res = self._post(f"/api/events/{ev['id']}/photos", {"uploader": "Sam", "exif": exif}, {"photo": [JPEG], "thumb": [JPEG]})
        self.assertEqual(res.status_code, 201)
        photo_id: str = res.get_json()["added"][0]["id"]
        self.assertNotIn("exif", res.get_json()["added"][0], "EXIF is not part of the event payload")

        folder: str = os.path.join(self.dir, _EVENTS_SUBDIR, "images", ev["id"])
        with open(os.path.join(folder, photo_id + "_exif.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"File name": "IMG_1.jpg", "Make": "Canon", "FNumber": "f/2.8"}, "plain JSON, GPS dropped")
        with open(os.path.join(folder, photo_id + ".jpg"), "rb") as f:
            self.assertEqual(f.read(), JPEG, "the photo itself is stored as uploaded")

        served = self._visitor().get(f"/api/events/{ev['id']}/photos/{photo_id}/exif")
        self.assertEqual(served.status_code, 200)
        self.assertEqual(served.get_json()["exif"], {"File name": "IMG_1.jpg", "Make": "Canon", "FNumber": "f/2.8"})

        # A photo without EXIF, an unknown photo and a bad ID.
        bare = self._post(f"/api/events/{ev['id']}/photos", {"uploader": "Pat"}, {"photo": [JPEG], "thumb": [JPEG]}).get_json()["added"][0]
        self.assertEqual(self.client.get(f"/api/events/{ev['id']}/photos/{bare['id']}/exif").get_json(), {"exif": {}})
        self.assertEqual(self.client.get(f"/api/events/{ev['id']}/photos/{'0' * 16}/exif").status_code, 404)
        self.assertEqual(self.client.get(f"/api/events/{ev['id']}/photos/..%2Fx/exif").status_code, 404)

        # Deleting the event removes the EXIF with the images.
        self.assertEqual(self.client.delete(f"/api/events/{ev['id']}").status_code, 200)
        self.assertFalse(os.path.exists(folder))

    def test_photo_viewer_markup(self) -> None:
        html: str = self.client.get("/events").get_data(as_text=True)
        for needle in ('id="ev-photo-dialog"', 'id="ev-photo-strip"', 'id="ev-photo-meta"', 'src="/static/exif.js"'):
            self.assertIn(needle, html)
        self.assertLess(html.index('src="/static/exif.js"'), html.index('src="/static/events.js"'))

    def test_non_image_upload_rejected(self) -> None:
        res = self._post("/api/events", _fields(), {"image": b"<svg onload=alert(1)></svg>"})
        self.assertEqual(res.status_code, 400)
        self.assertIn("image", res.get_json()["fields"])

    def test_update_keeps_photos_and_can_remove_image(self) -> None:
        ev: dict = self._post("/api/events", _fields(start=_iso(-1), end=_iso(1)), {"image": PNG}).get_json()
        self.assertEqual(self._post(f"/api/events/{ev['id']}/photos", {"uploader": "Sam"}, {"photo": [JPEG], "thumb": [JPEG]}).status_code, 201)

        res = self._post(f"/api/events/{ev['id']}", _fields(name="Edited", start=_iso(-1), end=_iso(1)), method="put")
        self.assertEqual(res.status_code, 200)
        edited: dict = res.get_json()
        self.assertEqual((edited["name"], edited["has_image"], len(edited["photos"])), ("Edited", True, 1))

        res = self._post(f"/api/events/{ev['id']}", _fields(start=_iso(-1), end=_iso(1), remove_image="1"), method="put")
        self.assertFalse(res.get_json()["has_image"])
        self.assertEqual(self.client.get(f"/events/{ev['id']}/image/cover").status_code, 404)

        res = self._post(f"/api/events/{ev['id']}", _fields(start=_iso(-1), end=_iso(1)), {"image": JPEG}, method="put")
        self.assertTrue(res.get_json()["has_image"])
        self.assertEqual(self.client.get(f"/events/{ev['id']}/image/cover_thumb").data, JPEG)

    def test_update_unknown_event(self) -> None:
        self.assertEqual(self._post("/api/events/" + "a" * 16, _fields(), method="put").status_code, 404)
        self.assertEqual(self._post("/api/events/not-an-id", _fields(), method="put").status_code, 404)

    def test_photo_upload_rules(self) -> None:
        upcoming: dict = self._post("/api/events", _fields()).get_json()
        res = self._post(f"/api/events/{upcoming['id']}/photos", {}, {"photo": [JPEG]})
        self.assertEqual(res.status_code, 409)

        past: dict = self._post("/api/events", _fields(start=_iso(-5), end=_iso(-4))).get_json()
        self.assertEqual(past["status"], "past")
        visitor = self._visitor().post(f"/api/events/{past['id']}/photos", data={"photo": (io.BytesIO(JPEG), "a.jpg")}, content_type="multipart/form-data")
        self.assertEqual(visitor.status_code, 409, "after the event, other members can't add photos")
        self.assertEqual(self._post(f"/api/events/{past['id']}/photos", {}, {"photo": [JPEG]}).status_code, 201, "admins can")

        # A repeating event between dates: last week's session ended, next one is still to come.
        repeating: dict = self._post("/api/events", _fields(recurrence="weekly", start=_iso(-48), end=_iso(-47), tz="America/New_York")).get_json()
        self.assertEqual(repeating["status"], "upcoming")
        self.assertEqual(self._post(f"/api/events/{repeating['id']}/photos", {}, {"photo": [JPEG]}).status_code, 201)

        active: dict = self._post("/api/events", _fields(start=_iso(-1), end=_iso(1))).get_json()
        res = self._post(f"/api/events/{active['id']}/photos", {"uploader": "Sam"}, {"photo": [JPEG, b"not an image", PNG], "thumb": [JPEG, JPEG, PNG]})
        self.assertEqual(res.status_code, 201)
        body: dict = res.get_json()
        self.assertEqual((len(body["added"]), body["rejected"]), (2, 1))
        photo_id: str = body["added"][0]["id"]
        self.assertEqual(self.client.get(f"/events/{active['id']}/image/{photo_id}").data, JPEG)
        self.assertEqual(len(self.client.get(f"/api/events/{active['id']}").get_json()["photos"]), 2)

        self.assertEqual(self._post(f"/api/events/{active['id']}/photos", {}).status_code, 400)

    def test_delete(self) -> None:
        ev: dict = self._post("/api/events", _fields(), {"image": PNG}).get_json()
        self.assertEqual(self.client.delete(f"/api/events/{ev['id']}").status_code, 200)
        self.assertEqual(self.client.get(f"/api/events/{ev['id']}").status_code, 404)
        self.assertEqual(self.client.get(f"/events/{ev['id']}/image/cover").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/events/{ev['id']}").status_code, 404)

    def test_image_route_rejects_traversal(self) -> None:
        for url in ("/events/..%2F..%2Fsalt/image/cover", "/events/abcdef12/image/..%2Fx", "/events/abcdef12/image/cover.img"):
            self.assertEqual(self.client.get(url).status_code, 404, url)

    def test_upload_too_large(self) -> None:
        big: bytes = b"\xff\xd8\xff" + b"\x00" * (41 * 1024 * 1024)
        res = self._post("/api/events", _fields(), {"image": big})
        self.assertEqual(res.status_code, 413)
        self.assertIn("too large", res.get_json()["error"])

    def test_events_are_stored_encrypted_on_disk(self) -> None:
        self._post("/api/events", _fields(name="Secret Picnic"))
        path: str = os.path.join(self.dir, _EVENTS_SUBDIR, _EVENTS_FILE)
        with open(path, encoding="utf-8") as f:
            self.assertNotIn("Secret Picnic", f.read())


class PhotoDownloadTests(_EventsServerCase):
    """Downloading one photo, or every photo of an event as a ZIP: the event's creator and admins."""

    def _event_with_photos(self) -> tuple[dict, list[dict]]:
        ev: dict = self._post("/api/events", _fields(name="Mesh Meetup!", start=_iso(-1), end=_iso(1)), {"image": PNG}).get_json()
        first = self._post(f"/api/events/{ev['id']}/photos", {"uploader": "Sam Smith"}, {"photo": [JPEG], "thumb": [JPEG]}).get_json()["added"]
        second = self._post(f"/api/events/{ev['id']}/photos", {}, {"photo": [PNG], "thumb": [PNG]}).get_json()["added"]
        return ev, first + second

    def test_single_photo_download(self) -> None:
        ev, photos = self._event_with_photos()
        res = self.client.get(f"/events/{ev['id']}/photos/{photos[0]['id']}/download")
        self.assertEqual((res.status_code, res.mimetype, res.data), (200, "image/jpeg", JPEG))
        self.assertEqual(res.headers["Content-Disposition"], f'attachment; filename="Mesh-Meetup-001-Sam-Smith-{photos[0]["id"]}.jpg"')
        res = self.client.get(f"/events/{ev['id']}/photos/{photos[1]['id']}/download")
        self.assertIn(f'-002-Anonymous-{photos[1]["id"]}.png"', res.headers["Content-Disposition"])
        # The cover is not a participant photo; unknown and malformed IDs are 404.
        self.assertEqual(self.client.get(f"/events/{ev['id']}/photos/cover/download").status_code, 404)
        self.assertEqual(self.client.get(f"/events/{ev['id']}/photos/{'0' * 16}/download").status_code, 404)

    def test_zip_download(self) -> None:
        import zipfile

        ev, photos = self._event_with_photos()
        res = self.client.get(f"/events/{ev['id']}/photos.zip")
        self.assertEqual((res.status_code, res.mimetype), (200, "application/zip"))
        self.assertIn('filename=Mesh-Meetup-photos.zip', res.headers["Content-Disposition"])
        with zipfile.ZipFile(io.BytesIO(res.data)) as archive:
            names: list[str] = archive.namelist()
            self.assertEqual(names, [f"001-Sam-Smith-{photos[0]['id']}.jpg", f"002-Anonymous-{photos[1]['id']}.png"])
            self.assertEqual(archive.read(names[0]), JPEG)
            self.assertEqual(archive.read(names[1]), PNG)
        res.close()

    def test_zip_with_no_photos(self) -> None:
        ev: dict = self._post("/api/events", _fields()).get_json()
        self.assertEqual(self.client.get(f"/events/{ev['id']}/photos.zip").status_code, 404)

    def test_other_members_cannot_download(self) -> None:
        ev, photos = self._event_with_photos()
        other = self._visitor()
        for url in (f"/events/{ev['id']}/photos/{photos[0]['id']}/download", f"/events/{ev['id']}/photos.zip"):
            self.assertEqual(other.get(url).status_code, 403, url)
        # Viewing still works for every member.
        self.assertEqual(other.get(f"/events/{ev['id']}/image/{photos[0]['id']}").status_code, 200)

    def test_download_button_starts_hidden(self) -> None:
        html: str = self.client.get("/events").get_data(as_text=True)
        self.assertRegex(html, r'id="ev-photo-download"[^>]*hidden')


class EventPermissionTests(_EventsServerCase):
    """Selbtoria members publish events and manage their own; admins manage all of them."""

    def setUp(self) -> None:
        super().setUp()
        self.owner = self._client_for("owner-id", name="Olive")

    def _create(self, client, **overrides) -> dict:
        res = client.post("/api/events", data=_fields(**overrides), content_type="multipart/form-data")
        self.assertEqual(res.status_code, 201, res.get_json())
        return res.get_json()

    def _put(self, client, event_id: str, **overrides):
        return client.put(f"/api/events/{event_id}", data=_fields(**overrides), content_type="multipart/form-data")

    def test_member_publishes_straight_away(self) -> None:
        ev: dict = self._create(self.owner)
        self.assertTrue(ev["approved"])
        self.assertTrue(ev["can_edit"])
        self.assertEqual(self.server._event_store.get(ev["id"])["creator"], "owner-id")
        self.assertEqual(len(self._visitor().get("/api/events").get_json()["events"]), 1)

    def test_creator_id_is_never_sent_to_the_browser(self) -> None:
        ev: dict = self._create(self.owner, start=_iso(-1), end=_iso(1))
        replies: list = [
            ev,
            self._visitor().get(f"/api/events/{ev['id']}").get_json(),
            self._visitor().get("/api/events").get_json()["events"][0],
            self._visitor().get("/api/events/upcoming").get_json()["events"][0],
            self._put(self.owner, ev["id"]).get_json(),
        ]
        for reply in replies:
            self.assertNotIn("creator", reply)

    def test_member_manages_their_own_event(self) -> None:
        ev: dict = self._create(self.owner, start=_iso(-1), end=_iso(1), recurrence="weekly")
        self.assertEqual(self._put(self.owner, ev["id"], name="Renamed").get_json()["name"], "Renamed")
        self.assertEqual(self.owner.delete(f"/api/events/{ev['id']}").status_code, 200)

    def test_other_members_cannot_change_it(self) -> None:
        ev: dict = self._create(self.owner)
        other = self._visitor()
        listed: dict = other.get("/api/events").get_json()
        self.assertTrue(listed["can_create"])
        self.assertFalse(listed["events"][0]["can_edit"])
        for res in (
            self._put(other, ev["id"], name="Hacked"),
            other.delete(f"/api/events/{ev['id']}"),
            other.post(f"/api/events/{ev['id']}/skip", json={"date": ev["start"][:10]}),
        ):
            self.assertEqual(res.status_code, 403)
        self.assertEqual(self.client.get(f"/api/events/{ev['id']}").get_json()["name"], "Mesh Meetup")

    def test_admin_manages_any_event(self) -> None:
        ev: dict = self._create(self.owner)
        self.assertTrue(self.client.get(f"/api/events/{ev['id']}").get_json()["can_edit"])
        self.assertEqual(self._put(self.client, ev["id"], name="Moderated").status_code, 200)
        self.assertEqual(self.server._event_store.get(ev["id"])["creator"], "owner-id", "editing keeps the creator")
        self.assertEqual(self.client.delete(f"/api/events/{ev['id']}").status_code, 200)

    def test_a_form_cannot_name_the_creator(self) -> None:
        ev: dict = self._create(self.owner, creator="other-member-id")
        self._put(self.owner, ev["id"], creator="other-member-id")
        self.assertEqual(self.server._event_store.get(ev["id"])["creator"], "owner-id")

    def test_events_without_a_creator_are_for_admins_only(self) -> None:
        clean, _ = EventStore.validate(_fields())
        ev: dict = self.server._event_store.create(clean)
        nameless = self._client_for("")
        for client in (self.owner, nameless):
            self.assertEqual(client.delete(f"/api/events/{ev['id']}").status_code, 403)
        self.assertEqual(self.client.delete(f"/api/events/{ev['id']}").status_code, 200)

    def test_late_photos_and_downloads_for_the_creator(self) -> None:
        ev: dict = self._create(self.owner, start=_iso(-5), end=_iso(-4))

        def upload(client):
            return client.post(f"/api/events/{ev['id']}/photos", data={"photo": (io.BytesIO(JPEG), "a.jpg")},
                               content_type="multipart/form-data")

        self.assertEqual(upload(self._visitor()).status_code, 409)
        res = upload(self.owner)
        self.assertEqual(res.status_code, 201)
        photo_id: str = res.get_json()["added"][0]["id"]
        download = self.owner.get(f"/events/{ev['id']}/photos/{photo_id}/download")
        self.assertEqual(download.status_code, 200)
        archive = self.owner.get(f"/events/{ev['id']}/photos.zip")
        self.assertEqual(archive.status_code, 200)
        archive.close()

    def test_signed_in_before_user_ids_were_kept(self) -> None:
        old = self._client_for("")
        self.assertFalse(old.get("/api/events").get_json()["can_create"])
        res = old.post("/api/events", data=_fields(), content_type="multipart/form-data")
        self.assertEqual(res.status_code, 403)
        self.assertIn("Sign in", res.get_json()["error"])

    def test_outsiders_cannot_create(self) -> None:
        for client in (self.server._app.test_client(), self._client_for("x", selbtoria=False)):
            res = client.post("/api/events", data=_fields(), content_type="multipart/form-data")
            self.assertEqual(res.status_code, 403)
        self.assertEqual(self.client.get("/api/events").get_json()["events"], [])

    def test_without_pocket_id_only_the_admin_password_edits(self) -> None:
        self._write_config(sso=False)
        with open(self.config_path, "a", encoding="utf-8") as f:
            f.write("AdminUsername = boss\nAdminPassword = hunter2\n")
        browser = self.server._app.test_client()
        self.assertFalse(browser.get("/api/events").get_json()["can_create"])
        browser.post("/admin/login", data={"username": "boss", "password": "hunter2"})
        self.assertTrue(browser.get("/api/events").get_json()["can_create"])
        self._create(browser)

    def test_passcode_sign_in_is_gone(self) -> None:
        self.assertIn(self.client.post("/api/events/auth", json={"passcode": "x"}).status_code, (404, 405))
        html: str = self.client.get("/events").get_data(as_text=True)
        self.assertNotIn("ev-auth", html)


class OwnerSkipDateTests(_EventsServerCase):
    """A member removes and restores one date of their own repeating event."""

    def test_owner_can_skip_and_restore_a_date(self) -> None:
        owner = self._client_for("owner-id")
        first = datetime.now(timezone.utc) + timedelta(days=2)
        res = owner.post("/api/events", content_type="multipart/form-data", data=_fields(
            recurrence="weekly", start=EventStore.format_time(first), end=EventStore.format_time(first + timedelta(hours=1)), tz="UTC"))
        self.assertEqual(res.status_code, 201, res.get_json())
        base: str = f"/api/events/{res.get_json()['id']}"
        day: str = (first + timedelta(days=7)).date().isoformat()
        skipped = owner.post(base + "/skip", json={"date": day})
        self.assertEqual((skipped.status_code, skipped.get_json()["skip_dates"]), (200, [day]))
        restored = owner.delete(f"{base}/skip/{day}")
        self.assertEqual(restored.status_code, 200)
        self.assertFalse(restored.get_json().get("skip_dates"))


class EventWriteHeaderTests(_EventsServerCase):
    """Changes need the Events page's header, which another site cannot send."""

    def test_changes_without_the_header_are_refused(self) -> None:
        event_id: str = self._post("/api/events", _fields()).get_json()["id"]
        self.client.environ_base.pop("HTTP_X_MESHBOT_EVENTS")
        base: str = f"/api/events/{event_id}"
        for method, path in (("post", "/api/events"), ("put", base), ("delete", base), ("post", base + "/approve"),
                             ("post", base + "/skip"), ("delete", base + "/skip/2026-12-17"), ("post", base + "/photos")):
            res = getattr(self.client, method)(path)
            self.assertEqual((res.status_code, res.get_json()["error"]), (403, _EVENTS_ERR_WRITE_HEADER), f"{method} {path}")
        self.assertEqual(self.client.get(base).status_code, 200)

    def test_session_cookie_is_same_site(self) -> None:
        self.assertEqual(self.server._app.config["SESSION_COOKIE_SAMESITE"], "Lax")


class NewEventReminderTests(_EventsServerCase):
    """A member's new event leaves a reminder, so it can be moderated."""

    def _reminders(self) -> list[str]:
        return [item["text"] for item in self.server._reminders.all()]

    def _add(self, client, name: str = "Bonfire"):
        return client.post("/api/events", data=_fields(name=name), content_type="multipart/form-data")

    def test_member_event_leaves_a_reminder(self) -> None:
        self.assertEqual(self._add(self._client_for("sam-id", name="Sam")).status_code, 201)
        self.assertEqual(self._reminders(), ['Check the new Selbtoria event "Bonfire", added by Sam.'])

    def test_admin_events_and_edits_leave_none(self) -> None:
        self.assertEqual(self._add(self.client).status_code, 201)
        self.assertEqual(self._reminders(), [])
        member = self._visitor()
        event_id: str = self._add(member, "Mine").get_json()["id"]
        member.put(f"/api/events/{event_id}", data=_fields(name="Mine again"), content_type="multipart/form-data")
        self.assertEqual(len(self._reminders()), 1)

    def test_event_is_kept_when_the_reminder_fails(self) -> None:
        with patch.object(self.server._reminders, "add", side_effect=OSError("disk full")):
            self.assertEqual(self._add(self._visitor()).status_code, 201)


class PendingEventTests(_EventsServerCase):
    """Events still waiting for approval (left over from visitor submissions) are for admins."""

    def _pending(self, image: bytes | None = None, **overrides) -> dict:
        clean, errors = EventStore.validate(_fields(**overrides))
        self.assertEqual(errors, {})
        event: dict = self.server._event_store.create(clean, has_image=image is not None, approved=False)
        if image is not None:
            self.server._event_store.save_cover(event["id"], image, image)
        return event

    def test_pending_is_hidden_from_members(self) -> None:
        event_id: str = self._pending(image=PNG)["id"]
        member = self._visitor()
        self.assertEqual(member.get("/api/events").get_json()["events"], [])
        self.assertEqual(member.get(f"/api/events/{event_id}").status_code, 404)
        self.assertEqual(member.get(f"/events/{event_id}/image/cover").status_code, 404)
        self.assertEqual(member.delete(f"/api/events/{event_id}").status_code, 404)
        self.assertFalse(self.client.get(f"/api/events/{event_id}").get_json()["approved"])
        self.assertEqual(self.client.get(f"/events/{event_id}/image/cover").data, PNG)

    def test_only_an_admin_approves(self) -> None:
        event_id: str = self._pending(start=_iso(-1), end=_iso(1))["id"]
        res = self._post(f"/api/events/{event_id}/photos", {}, {"photo": [JPEG]})
        self.assertEqual(res.status_code, 409, "no photos before approval")
        member = self._visitor()
        self.assertEqual(member.post(f"/api/events/{event_id}/approve").status_code, 403)
        self.assertTrue(self.client.post(f"/api/events/{event_id}/approve").get_json()["approved"])
        self.assertEqual(len(member.get("/api/events").get_json()["events"]), 1)
        self.assertEqual(self.client.post("/api/events/" + "a" * 16 + "/approve").status_code, 404)

    def test_editing_keeps_approval_state(self) -> None:
        event_id: str = self._pending()["id"]
        res = self._post(f"/api/events/{event_id}", _fields(name="Fixed"), method="put")
        self.assertFalse(res.get_json()["approved"], "editing does not publish it")

    def test_unreviewed_event_is_deleted_once_it_ends(self) -> None:
        pending_id: str = self._pending(image=PNG, start=_iso(1), end=_iso(2))["id"]
        approved_id: str = self._pending(name="Approved Later", start=_iso(1), end=_iso(2))["id"]
        self.client.post(f"/api/events/{approved_id}/approve")
        img_dir: str = os.path.join(self.dir, _EVENTS_SUBDIR, "images", pending_id)
        self.assertTrue(os.path.isdir(img_dir))
        store: EventStore = self.server._event_store
        later: datetime = datetime.now(timezone.utc) + timedelta(hours=3)
        self.assertEqual([e["name"] for e in store.list_events(now=later)], ["Approved Later"])
        self.assertFalse(os.path.exists(img_dir), "its picture is deleted too")
        self.assertEqual(store.get(approved_id, now=later)["status"], "past")

    def test_old_events_without_flag_count_as_approved(self) -> None:
        self.assertTrue(EventStore.is_approved({"id": "x"}))
        self.assertFalse(EventStore.is_approved({"id": "x", "approved": False}))


class CalendarFileTests(_EventsServerCase):
    """'Add to calendar': the .ics download (Google/Outlook links are built in the browser)."""

    def _unfold(self, text: str) -> str:
        return text.replace("\r\n ", "")

    def test_ics_contents(self) -> None:
        ev: dict = self._post("/api/events", _fields(
            name="Mesh Meetup; Radios, Antennas",
            start="2026-12-05T23:00:00Z", end="2026-12-06T01:30:00Z",
            description="Line one\nBring coax, connectors; snacks \\ drinks",
        )).get_json()
        res = self._visitor().get(f"/events/{ev['id']}/calendar.ics")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.mimetype, "text/calendar")
        self.assertIn('attachment; filename="Mesh-Meetup-Radios-Antennas.ics"', res.headers["Content-Disposition"])
        raw: str = res.get_data(as_text=True)
        self.assertTrue(raw.startswith("BEGIN:VCALENDAR\r\n") and raw.endswith("END:VCALENDAR\r\n"))
        self.assertNotIn("\n", raw.replace("\r\n", ""), "only CRLF line endings")
        for line in raw.split("\r\n"):
            self.assertLessEqual(len(line.encode("utf-8")), 75, line)
        text: str = self._unfold(raw)
        self.assertIn("DTSTART:20261205T230000Z\r\n", text)
        self.assertIn("DTEND:20261206T013000Z\r\n", text)
        self.assertIn(f"UID:{ev['id']}@meshbot-events\r\n", text)
        self.assertIn("SUMMARY:Mesh Meetup\\; Radios\\, Antennas\r\n", text)
        self.assertIn("LOCATION:1 Main St\\, Dayton\\, OH\r\n", text)
        self.assertIn("Line one\\nBring coax\\, connectors\\; snacks \\\\ drinks", text)
        self.assertIn("Website: https://example.com", text)
        self.assertIn(f"URL:http://localhost/events?id={ev['id']}\r\n", text)

    def test_online_event_uses_meeting_link(self) -> None:
        ev: dict = self._post("/api/events", _fields(location_type="online", location_link="https://meet.example.com/net")).get_json()
        text: str = self._unfold(self.client.get(f"/events/{ev['id']}/calendar.ics").get_data(as_text=True))
        self.assertIn("LOCATION:https://meet.example.com/net\r\n", text)
        self.assertIn("Join online: https://meet.example.com/net", text)

    def test_long_unicode_lines_are_folded_safely(self) -> None:
        ics: str = build_ics({"id": "abcdef1234", "name": "🎉 Événement " * 20, "start": "2026-12-05T23:00:00Z", "end": "2026-12-06T01:00:00Z"}, "http://x/events?id=abcdef1234")
        for line in ics.split("\r\n"):
            self.assertLessEqual(len(line.encode("utf-8")), 75)
        self.assertIn("SUMMARY:" + "🎉 Événement " * 20, self._unfold(ics))

    def test_pending_and_unknown_events_are_not_downloadable(self) -> None:
        clean, _ = EventStore.validate(_fields(name="Pending One"))
        pending_id: str = self.server._event_store.create(clean, approved=False)["id"]
        visitor = self._visitor()
        self.assertEqual(visitor.get(f"/events/{pending_id}/calendar.ics").status_code, 404)
        self.assertEqual(self.client.get(f"/events/{pending_id}/calendar.ics").status_code, 200)
        self.assertEqual(visitor.get("/events/" + "a" * 16 + "/calendar.ics").status_code, 404)
        self.assertEqual(visitor.get("/events/..%2F..%2Fx/calendar.ics").status_code, 404)


class AllDayEventTests(_EventsServerCase):
    """All-day events: dates instead of times, midnight to midnight."""

    def _all_day(self, first: str, last: str, **extra) -> dict:
        values: dict = {"start": "", "end": ""}
        values.update(extra)
        return _fields(all_day="1", start_day=first, end_day=last, **values)

    def test_validation_keeps_dates_and_spans_midnight_to_midnight(self) -> None:
        clean, errors = EventStore.validate(self._all_day("2026-12-05", "2026-12-06"))
        self.assertEqual(errors, {})
        self.assertTrue(clean["all_day"])
        self.assertEqual((clean["start_day"], clean["end_day"]), ("2026-12-05", "2026-12-06"))
        # Without browser times, falls back to UTC midnights; the end is the
        # midnight after the last day.
        self.assertEqual((clean["start"], clean["end"]), ("2026-12-05T00:00:00Z", "2026-12-07T00:00:00Z"))

    def test_browser_local_midnights_are_kept(self) -> None:
        clean, errors = EventStore.validate(self._all_day("2026-12-05", "2026-12-05", start="2026-12-05T05:00:00Z", end="2026-12-06T05:00:00Z"))
        self.assertEqual(errors, {})
        self.assertEqual((clean["start"], clean["end"]), ("2026-12-05T05:00:00Z", "2026-12-06T05:00:00Z"))

    def test_bad_dates_are_rejected(self) -> None:
        _, errors = EventStore.validate(self._all_day("2026-12-06", "2026-12-05"))
        self.assertIn("end", errors)
        _, errors = EventStore.validate(self._all_day("", "2026-12-05"))
        self.assertEqual(errors.get("start"), "Start date is required.")
        _, errors = EventStore.validate(self._all_day("2026-02-30", "2026-03-01"))
        self.assertIn("start", errors)

    def test_timed_events_are_unchanged(self) -> None:
        clean, errors = EventStore.validate(_fields(start_day="2026-12-05", end_day="2026-12-06"))
        self.assertEqual(errors, {})
        self.assertFalse(clean["all_day"])
        self.assertEqual((clean["start_day"], clean["end_day"]), ("", ""))

    def test_saved_and_switched_back(self) -> None:
        ev: dict = self._post("/api/events", self._all_day("2026-12-05", "2026-12-06")).get_json()
        self.assertTrue(ev["all_day"])
        self.assertEqual(self.client.get(f"/api/events/{ev['id']}").get_json()["end_day"], "2026-12-06")
        timed: dict = self._post(f"/api/events/{ev['id']}", _fields(start="2026-12-05T18:00:00Z", end="2026-12-05T20:00:00Z"), method="put").get_json()
        self.assertFalse(timed["all_day"])
        self.assertEqual(timed["start_day"], "")

    def test_calendar_file_uses_date_values(self) -> None:
        ev: dict = self._post("/api/events", self._all_day("2026-12-31", "2027-01-01")).get_json()
        text: str = self.client.get(f"/events/{ev['id']}/calendar.ics").get_data(as_text=True)
        self.assertIn("DTSTART;VALUE=DATE:20261231\r\n", text)
        self.assertIn("DTEND;VALUE=DATE:20270102\r\n", text)
        self.assertNotIn("DTSTART:", text)

    def test_members_can_add_all_day_events_for_today(self) -> None:
        today: str = datetime.now(timezone.utc).date().isoformat()
        res = self._visitor().post("/api/events", data=self._all_day(today, today), content_type="multipart/form-data")
        self.assertEqual(res.status_code, 201)


class RecurringEventTests(_EventsServerCase):
    """Repeating events: weekly, every other week, monthly, yearly."""

    NY: str = "America/New_York"

    def _repeat(self, recurrence: str, start: str, end: str, **extra) -> dict:
        return _fields(recurrence=recurrence, start=start, end=end, tz=self.NY, **extra)

    def _clean(self, **kw) -> dict:
        clean, errors = EventStore.validate(self._repeat(**kw))
        self.assertEqual(errors, {})
        return clean

    @staticmethod
    def _starts(event: dict, count: int) -> list[str]:
        result: list[str] = []
        for start, _ in occurrences(event):
            result.append(EventStore.format_time(start))
            if len(result) == count:
                break
        return result

    def test_last_ended_occurrence_reports_todays_finished_session(self) -> None:
        clean = self._clean(recurrence="biweekly", start="2026-12-12T18:00:00Z", end="2026-12-12T20:00:00Z")
        now = datetime(2026, 12, 12, 23, 0, tzinfo=timezone.utc)
        shown = EventStore.with_status(clean, now)
        self.assertEqual(shown["status"], "upcoming", "next session is Dec 26")
        self.assertEqual(shown["last_ended_end"], "2026-12-12T20:00:00Z")
        before = EventStore.with_status(clean, datetime(2026, 12, 12, 19, 0, tzinfo=timezone.utc))
        self.assertEqual(before["last_ended_end"], "", "still in progress → nothing ended yet")

    # ── validation ──
    def test_validation_stores_repeat_fields(self) -> None:
        clean = self._clean(recurrence="biweekly", start="2026-12-03T00:00:00Z", end="2026-12-03T02:00:00Z", repeat_until="2027-03-01")
        self.assertEqual((clean["recurrence"], clean["repeat_until"], clean["tz"]), ("biweekly", "2027-03-01", self.NY))
        clean, errors = EventStore.validate(_fields(recurrence="", repeat_until="2027-03-01"))
        self.assertEqual(errors, {})
        self.assertEqual((clean["recurrence"], clean["repeat_until"]), ("", ""), "no repeat → no end date kept")

    def test_validation_rejects_bad_values(self) -> None:
        _, errors = EventStore.validate(_fields(recurrence="daily"))
        self.assertIn("recurrence", errors)
        _, errors = EventStore.validate(self._repeat("weekly", "2026-12-03T00:00:00Z", "2026-12-03T02:00:00Z", repeat_until="2026-12-01"))
        self.assertIn("repeat_until", errors)
        _, errors = EventStore.validate(self._repeat("weekly", "2026-12-03T00:00:00Z", "2026-12-03T02:00:00Z", repeat_until="2026-13-01"))
        self.assertIn("repeat_until", errors)
        clean, errors = EventStore.validate(_fields(recurrence="weekly", tz="Not/AZone"))
        self.assertEqual((errors, clean["tz"]), ({}, ""), "unknown time zone is dropped, not an error")

    # ── occurrences ──
    def test_weekly_keeps_local_time_across_daylight_saving(self) -> None:
        # Thursdays 7 PM New York: 00:00Z in winter (EST), 23:00Z in summer (EDT).
        ev = self._clean(recurrence="weekly", start="2027-03-05T00:00:00Z", end="2027-03-05T02:00:00Z")
        self.assertEqual(self._starts(ev, 3), ["2027-03-05T00:00:00Z", "2027-03-12T00:00:00Z", "2027-03-18T23:00:00Z"])

    def test_biweekly_is_every_14_days(self) -> None:
        ev = self._clean(recurrence="biweekly", start="2026-12-03T00:00:00Z", end="2026-12-03T02:00:00Z")
        self.assertEqual(self._starts(ev, 3), ["2026-12-03T00:00:00Z", "2026-12-17T00:00:00Z", "2026-12-31T00:00:00Z"])

    def test_monthly_on_the_31st_skips_short_months(self) -> None:
        ev = self._clean(recurrence="monthly", start="2027-01-31T17:00:00Z", end="2027-01-31T18:00:00Z")
        days: list[str] = [s[:10] for s in self._starts(ev, 4)]
        self.assertEqual(days, ["2027-01-31", "2027-03-31", "2027-05-31", "2027-07-31"])

    def test_yearly_on_feb_29_only_in_leap_years(self) -> None:
        ev = self._clean(recurrence="yearly", start="2028-02-29T17:00:00Z", end="2028-02-29T18:00:00Z")
        self.assertEqual([s[:10] for s in self._starts(ev, 2)], ["2028-02-29", "2032-02-29"])

    def test_until_is_inclusive(self) -> None:
        ev = self._clean(recurrence="weekly", start="2026-12-03T00:00:00Z", end="2026-12-03T02:00:00Z", repeat_until="2026-12-16")
        # Local dates Dec 2, 9, 16 (7 PM New York) — the 16th is included.
        self.assertEqual(len(list(occurrences(ev))), 3)

    def test_all_day_repeats_keep_their_dates(self) -> None:
        ev = self._clean(recurrence="monthly", start="", end="", all_day="1", start_day="2026-12-05", end_day="2026-12-06")
        spans = [(EventStore.format_time(s), EventStore.format_time(e)) for s, e in list(occurrences(ev))[:2]]
        self.assertEqual(spans, [("2026-12-05T05:00:00Z", "2026-12-07T05:00:00Z"), ("2027-01-05T05:00:00Z", "2027-01-07T05:00:00Z")])

    # ── status, archiving, photos ──
    def test_status_follows_the_current_or_next_date(self) -> None:
        ev = self._clean(recurrence="weekly", start="2026-11-05T00:00:00Z", end="2026-11-05T02:00:00Z")
        during = EventStore.with_status(ev, datetime(2026, 11, 26, 1, 0, tzinfo=timezone.utc))
        self.assertEqual((during["status"], during["occurrence_start"]), ("active", "2026-11-26T00:00:00Z"))
        between = EventStore.with_status(ev, datetime(2026, 11, 27, 12, 0, tzinfo=timezone.utc))
        self.assertEqual((between["status"], between["occurrence_start"]), ("upcoming", "2026-12-03T00:00:00Z"))
        ended = dict(ev, repeat_until="2026-11-19")
        after = EventStore.with_status(ended, datetime(2026, 11, 27, tzinfo=timezone.utc))
        self.assertEqual((after["status"], after["occurrence_start"]), ("past", "2026-11-19T00:00:00Z"))

    def test_repeating_event_stays_current_until_its_last_date(self) -> None:
        open_ended: dict = self._post("/api/events", self._repeat("weekly", _iso(-24 * 20), _iso(-24 * 20 + 2))).get_json()
        finished: dict = self._post("/api/events", self._repeat("weekly", _iso(-24 * 30), _iso(-24 * 30 + 2), repeat_until=(datetime.now(timezone.utc) - timedelta(days=9)).date().isoformat())).get_json()
        self.assertEqual(open_ended["status"], "upcoming")
        self.assertEqual(finished["status"], "past")
        with open(os.path.join(self.dir, _EVENTS_SUBDIR, _EVENTS_HISTORY_FILE), encoding="utf-8") as f:
            history_raw: str = f.read()
        current: list = self.server._event_store._read_file(_EVENTS_FILE)
        self.assertEqual([e["id"] for e in current], [open_ended["id"]])
        self.assertTrue(history_raw)

    def test_photos_can_be_added_during_a_later_date(self) -> None:
        # First date a week ago; today's repeat is happening now.
        ev: dict = self._post("/api/events", self._repeat("weekly", _iso(-24 * 7 - 1), _iso(-24 * 7 + 2))).get_json()
        self.assertEqual(ev["status"], "active")
        res = self._visitor().post(f"/api/events/{ev['id']}/photos", data={"photo": (io.BytesIO(JPEG), "p.jpg")}, content_type="multipart/form-data")
        self.assertEqual(res.status_code, 201)

    def test_members_can_add_a_series_that_is_still_going(self) -> None:
        member = self._visitor()
        going = member.post("/api/events", data=self._repeat("monthly", _iso(-24 * 40), _iso(-24 * 40 + 2)), content_type="multipart/form-data")
        self.assertEqual(going.status_code, 201)

    # ── calendar file ──
    def test_calendar_file_has_rrule_and_time_zone(self) -> None:
        ev: dict = self._post("/api/events", self._repeat("biweekly", "2026-12-04T00:00:00Z", "2026-12-04T02:00:00Z", repeat_until="2027-02-25")).get_json()
        text: str = self.client.get(f"/events/{ev['id']}/calendar.ics").get_data(as_text=True).replace("\r\n ", "")
        self.assertIn("DTSTART;TZID=America/New_York:20261203T190000\r\n", text)
        self.assertIn("DTEND;TZID=America/New_York:20261203T210000\r\n", text)
        self.assertIn("RRULE:FREQ=WEEKLY;INTERVAL=2;UNTIL=20270226T045959Z\r\n", text)

    def test_calendar_file_all_day_repeat(self) -> None:
        ev: dict = self._post("/api/events", _fields(recurrence="yearly", all_day="1", start_day="2026-12-25", end_day="2026-12-25", start="", end="", repeat_until="2030-12-25")).get_json()
        text: str = self.client.get(f"/events/{ev['id']}/calendar.ics").get_data(as_text=True)
        self.assertIn("DTSTART;VALUE=DATE:20261225\r\n", text)
        self.assertIn("RRULE:FREQ=YEARLY;UNTIL=20301225\r\n", text)

    def test_one_off_events_are_unchanged(self) -> None:
        ev: dict = self._post("/api/events", _fields()).get_json()
        self.assertEqual((ev["recurrence"], ev["occurrence_start"]), ("", ev["start"]))
        text: str = self.client.get(f"/events/{ev['id']}/calendar.ics").get_data(as_text=True)
        self.assertNotIn("RRULE", text)


class UpcomingAgendaTests(_EventsServerCase):
    """/api/events/upcoming: the dashboard's Events panel."""

    def _upcoming(self, client=None, **params) -> list:
        query: str = "&".join(f"{k}={v}" for k, v in params.items())
        res = (client or self._visitor()).get("/api/events/upcoming" + (f"?{query}" if query else ""))
        self.assertEqual(res.status_code, 200)
        return res.get_json()["events"]

    def test_happening_now_first_then_soonest(self) -> None:
        self._post("/api/events", _fields(name="Later", start=_iso(48), end=_iso(50)))
        self._post("/api/events", _fields(name="Sooner", start=_iso(5), end=_iso(6)))
        self._post("/api/events", _fields(name="Now", start=_iso(-1), end=_iso(1)))
        items = self._upcoming()
        self.assertEqual([i["name"] for i in items], ["Now", "Sooner", "Later"])
        self.assertEqual([i["status"] for i in items], ["active", "upcoming", "upcoming"])
        self.assertTrue(all(set(i) >= {"id", "start", "end", "location", "recurrence"} for i in items))

    def test_past_and_far_future_left_out(self) -> None:
        self._post("/api/events", _fields(name="Done", start=_iso(-5), end=_iso(-4)))
        self._post("/api/events", _fields(name="Far", start=_iso(24 * 40), end=_iso(24 * 40 + 1)))
        self._post("/api/events", _fields(name="Soon", start=_iso(24 * 3), end=_iso(24 * 3 + 1)))
        self.assertEqual([i["name"] for i in self._upcoming()], ["Soon"])
        self.assertEqual([i["name"] for i in self._upcoming(days=60)], ["Soon", "Far"])

    def test_repeats_listed_once_per_date(self) -> None:
        self._post("/api/events", _fields(name="Weekly Net", start=_iso(2), end=_iso(3), recurrence="weekly", tz="America/New_York"))
        items = self._upcoming(days=30)
        self.assertEqual(len(items), 5, "dates in the next 30 days: +2h, +7d, +14d, +21d, +28d")
        self.assertTrue(all(i["name"] == "Weekly Net" and i["recurrence"] == "weekly" for i in items))
        self.assertEqual(len(set(i["start"] for i in items)), 5)

    def test_limit(self) -> None:
        self._post("/api/events", _fields(name="Weekly Net", start=_iso(2), end=_iso(3), recurrence="weekly"))
        self.assertEqual(len(self._upcoming(days=365, limit=3)), 3)
        self.assertEqual(len(self._upcoming(days=365)), 8, "default limit is 8")

    def test_limit_counts_only_upcoming(self) -> None:
        for n in range(3):
            self._post("/api/events", _fields(name=f"Now {n}", start=_iso(-1), end=_iso(1)))
        for n in range(3):
            self._post("/api/events", _fields(name=f"Next {n}", start=_iso(5 + n), end=_iso(6 + n)))
        items = self._upcoming(limit=2)
        self.assertEqual([i["status"] for i in items], ["active"] * 3 + ["upcoming"] * 2,
                         "every happening-now date, plus up to `limit` upcoming ones")

    def test_recurrence_label(self) -> None:
        self._post("/api/events", _fields(name="Net", start=_iso(2), end=_iso(3), recurrence="biweekly"))
        self._post("/api/events", _fields(name="Once", start=_iso(4), end=_iso(5)))
        items: dict = {i["name"]: i for i in self._upcoming()}
        self.assertEqual(items["Net"]["recurrence_label"], "Every other week")
        self.assertEqual(items["Once"]["recurrence_label"], "")

    def test_pending_events_never_listed(self) -> None:
        clean, _ = EventStore.validate(_fields(name="Pending"))
        self.server._event_store.create(clean, approved=False)
        self.assertEqual(self._upcoming(), [])
        self.assertEqual(self._upcoming(client=self.client), [], "not even for admins")

    def test_all_day_dates_in_event_time_zone(self) -> None:
        first = (datetime.now(timezone.utc) + timedelta(days=3)).date()
        self._post("/api/events", _fields(name="Field Day", all_day="1", start_day=first.isoformat(), end_day=(first + timedelta(days=1)).isoformat(),
                                          start="", end="", tz="America/New_York"))
        item = self._upcoming()[0]
        self.assertTrue(item["all_day"])
        self.assertEqual((item["first_day"], item["last_day"]), (first.isoformat(), (first + timedelta(days=1)).isoformat()))

    def test_bad_parameters_fall_back(self) -> None:
        res = self._visitor().get("/api/events/upcoming?days=abc&limit=-4")
        self.assertEqual((res.status_code, res.get_json()["days"]), (200, 30))


class JoyPageTests(_EventsServerCase):
    """The Joy page and its /api/joy/lists endpoint."""

    def _write(self, name: str, data: object) -> None:
        with open(os.path.join(self.dir, name), "w", encoding="utf-8") as f:
            json.dump(data, f)

    def test_page_and_menu_order(self) -> None:
        html: str = self.client.get("/joy").get_data(as_text=True)
        self.assertIn('src="/static/joy.js"', html)
        nav: list = [h for h in ("/chat", "/joy", "/history") if f'href="{h}"' in html]
        self.assertEqual(nav, ["/chat", "/joy", "/history"])
        self.assertLess(html.index('href="/chat" class="nav-dropdown-item'), html.index('href="/joy" class="nav-link'))
        self.assertLess(html.index('href="/joy" class="nav-link'), html.index('href="/history" class="nav-link'))
        self.assertIn('href="/joy" class="nav-link active"', html)
        self.assertIn('href="/events" class="joy-upcoming-link"', html, "link to upcoming events")

    def test_mesh_menu_and_dashboard(self) -> None:
        html: str = self.client.get("/mesh").get_data(as_text=True)
        self.assertIn('src="/static/mesh.js"', html)
        self.assertIn('id="dash-map"', html)
        start: int = html.index("&#128225; Mesh")
        menu: str = html[start:html.index("</div>", start)]
        self.assertEqual([h for h in ("/mesh", "/nodes", "/map", "/chat") if f'href="{h}"' in menu], ["/mesh", "/nodes", "/map", "/chat"])
        self.assertIn('href="/mesh" class="nav-dropdown-item active"', html)
        for page in ("/nodes", "/map", "/chat"):
            self.assertIn("nav-dropdown-trigger active\" aria-haspopup=\"true\">&#128225; Mesh", self.client.get(page).get_data(as_text=True))

    def test_dashboard_has_no_map(self) -> None:
        html: str = self.client.get("/").get_data(as_text=True)
        self.assertNotIn('id="dash-map"', html)
        self.assertNotIn("leaflet.js", html)
        self.assertIn('id="dash-history"', html)

    def test_dashboard_joy_hero_layout_with_now_banner(self) -> None:
        html: str = self.client.get("/").get_data(as_text=True)
        self.assertIn('id="dash-now-banner" aria-label="Happening now" hidden', html, "banner starts hidden")
        order: list[int] = [html.index(f'id="{i}"') for i in ("dash-now-banner", "dash-joy", "dash-events", "dash-chat", "dash-history")]
        self.assertEqual(order, sorted(order), "banner, then Joy beside Coming up, then Chat | History")
        for title in ('href="/events" class="home-section-title"', 'href="/chat" class="home-section-title"', 'href="/history" class="home-section-title"'):
            self.assertIn(title, html, "each section title opens its full page")
        self.assertNotIn("dash-left", html)
        self.assertNotIn("dash-right", html)

    def test_dashboard_joy_title_links_to_page(self) -> None:
        self.assertIn('<a href="/joy" class="home-joy-title"', self.client.get("/").get_data(as_text=True))

    def test_lists(self) -> None:
        self._write("affirmations.json", [f"Affirmation {i}" for i in range(10)])
        self._write("zen_quotes.json", [{"q": f"Quote {i}", "a": f"Author {i}", "h": "<b>x</b>"} for i in range(40)])
        self._write("jokes.json", [f"Joke {i}" for i in range(28)])
        data: dict = self._visitor().get("/api/joy/lists").get_json()
        self.assertEqual(data["affirmations"], [f"Affirmation {i}" for i in range(10)], "every affirmation, in order")
        self.assertEqual(len(data["quotes"]), 10)
        self.assertEqual(set(data["quotes"][0]), {"quote", "author"}, "no raw HTML passed through")
        self.assertEqual(len(data["jokes"]), 5)
        self.assertEqual(len(set(data["jokes"])), 5, "no repeats within a set")
        custom: dict = self._visitor().get("/api/joy/lists?quotes=3&jokes=2").get_json()
        self.assertEqual((len(custom["quotes"]), len(custom["jokes"])), (3, 2))

    def test_missing_or_bad_files_give_empty_lists(self) -> None:
        with open(os.path.join(self.dir, "jokes.json"), "w", encoding="utf-8") as f:
            f.write("not json")
        data: dict = self._visitor().get("/api/joy/lists?quotes=abc").get_json()
        self.assertEqual(data, {"affirmations": [], "quotes": [], "jokes": []})


class UpcomingThumbnailTests(_EventsServerCase):
    """The dashboard agenda says which events have a picture (for thumbnails)."""

    def test_has_image_and_version(self) -> None:
        self._post("/api/events", _fields(name="With Picture", start=_iso(5), end=_iso(6)), {"image": PNG, "image_thumb": JPEG})
        self._post("/api/events", _fields(name="No Picture", start=_iso(7), end=_iso(8)))
        items: dict = {i["name"]: i for i in self._visitor().get("/api/events/upcoming").get_json()["events"]}
        self.assertTrue(items["With Picture"]["has_image"])
        self.assertTrue(items["With Picture"]["updated_at"])
        self.assertFalse(items["No Picture"]["has_image"])
        thumb = self._visitor().get(f"/events/{items['With Picture']['id']}/image/cover_thumb")
        self.assertEqual((thumb.status_code, thumb.data), (200, JPEG))


class SkipDateTests(_EventsServerCase):
    """Removing (and restoring) a single date of a repeating event."""

    NY: str = "America/New_York"

    def _weekly(self, **extra) -> dict:
        # Wednesdays 7–9 PM New York, from Dec 2, 2026.
        fields = _fields(name="Weekly Net", start="2026-12-03T00:00:00Z", end="2026-12-03T02:00:00Z", recurrence="weekly", tz=self.NY)
        fields.update(extra)
        return self._post("/api/events", fields).get_json()

    def _skip(self, event_id: str, day: str, client=None):
        return (client or self.client).post(f"/api/events/{event_id}/skip", json={"date": day})

    @staticmethod
    def _local_days(event: dict, count: int) -> list[str]:
        zone = ZoneInfo("America/New_York")
        days: list[str] = []
        for start, _ in occurrences(event):
            days.append(start.astimezone(zone).date().isoformat())
            if len(days) == count:
                break
        return days

    def test_skip_removes_only_that_date_and_restore_brings_it_back(self) -> None:
        ev: dict = self._weekly()
        res = self._skip(ev["id"], "2026-12-09")
        self.assertEqual(res.status_code, 200, res.get_json())
        self.assertEqual(res.get_json()["skip_dates"], ["2026-12-09"])
        stored: dict = self.client.get(f"/api/events/{ev['id']}").get_json()
        self.assertEqual(self._local_days(stored, 3), ["2026-12-02", "2026-12-16", "2026-12-23"])
        res = self.client.delete(f"/api/events/{ev['id']}/skip/2026-12-09")
        self.assertEqual(res.get_json()["skip_dates"], [])
        stored = self.client.get(f"/api/events/{ev['id']}").get_json()
        self.assertEqual(self._local_days(stored, 3), ["2026-12-02", "2026-12-09", "2026-12-16"])

    def test_skipping_the_first_date_moves_the_next_date_up(self) -> None:
        ev: dict = self._weekly()
        res = self._skip(ev["id"], "2026-12-02").get_json()
        if datetime.now(timezone.utc) < datetime(2026, 12, 3, tzinfo=timezone.utc):
            self.assertEqual(res["occurrence_start"], "2026-12-10T00:00:00Z")

    def test_rules(self) -> None:
        ev: dict = self._weekly()
        self.assertEqual(self._skip(ev["id"], "2026-12-10").status_code, 400, "a Thursday isn't one of its dates")
        self.assertEqual(self._skip(ev["id"], "not-a-date").status_code, 400)
        one_off: dict = self._post("/api/events", _fields()).get_json()
        self.assertEqual(self._skip(one_off["id"], one_off["start"][:10]).status_code, 400, "one-off events have no single dates")
        self.assertEqual(self._skip("a" * 16, "2026-12-09").status_code, 404)
        res = self._skip(ev["id"], "2026-12-09", client=self._visitor())
        self.assertEqual(res.status_code, 403, "not their event")
        self.assertEqual(self._visitor().delete(f"/api/events/{ev['id']}/skip/2026-12-09").status_code, 403)

    def test_skipped_date_happening_now_is_not_active(self) -> None:
        # Repeats weekly; today's date is happening right now.
        ev: dict = self._post("/api/events", _fields(start=_iso(-24 * 7 - 1), end=_iso(-24 * 7 + 2), recurrence="weekly")).get_json()
        self.assertEqual(ev["status"], "active")
        today: str = (datetime.now(timezone.utc) - timedelta(hours=1)).date().isoformat()
        skipped: dict = self._skip(ev["id"], today).get_json()
        self.assertEqual(skipped["status"], "upcoming")
        res = self._visitor().post(f"/api/events/{ev['id']}/photos", data={"photo": (io.BytesIO(JPEG), "p.jpg")}, content_type="multipart/form-data")
        self.assertEqual(res.status_code, 409, "no photo uploads on a removed date")
        upcoming: list = self._visitor().get("/api/events/upcoming").get_json()["events"]
        self.assertFalse(any(o["status"] == "active" for o in upcoming))

    def test_editing_the_series_keeps_skipped_dates(self) -> None:
        ev: dict = self._weekly()
        self._skip(ev["id"], "2026-12-09")
        res = self._post(f"/api/events/{ev['id']}", _fields(name="Renamed Net", start="2026-12-03T00:00:00Z", end="2026-12-03T02:00:00Z", recurrence="weekly", tz=self.NY), method="put")
        self.assertEqual(res.get_json()["skip_dates"], ["2026-12-09"])

    def test_calendar_file_excludes_skipped_dates(self) -> None:
        ev: dict = self._weekly()
        self._skip(ev["id"], "2026-12-09")
        self._skip(ev["id"], "2026-12-23")
        text: str = self.client.get(f"/events/{ev['id']}/calendar.ics").get_data(as_text=True).replace("\r\n ", "")
        self.assertIn("EXDATE;TZID=America/New_York:20261209T190000\r\n", text)
        self.assertIn("EXDATE;TZID=America/New_York:20261223T190000\r\n", text)
        all_day: dict = self._post("/api/events", _fields(recurrence="monthly", all_day="1", start_day="2026-12-05", end_day="2026-12-05", start="", end="")).get_json()
        self._skip(all_day["id"], "2027-01-05")
        text = self.client.get(f"/events/{all_day['id']}/calendar.ics").get_data(as_text=True)
        self.assertIn("EXDATE;VALUE=DATE:20270105\r\n", text)


class EventStoreExternalMediaTests(unittest.TestCase):
    """Images live on an external drive; they must move there and fail clearly when it is missing."""

    def setUp(self) -> None:
        self.dir: str = tempfile.mkdtemp()
        self.drive: str = os.path.join(self.dir, "drive")
        self.images: str = os.path.join(self.drive, "media", "events")
        self.events: str = os.path.join(self.dir, "Events")
        os.makedirs(self.drive)
        self.mounted: bool = False
        patcher = mock.patch("os.path.ismount", side_effect=lambda p: self.mounted and os.path.abspath(p) == os.path.abspath(self.drive))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(shutil.rmtree, self.dir, True)

    def _store(self) -> EventStore:
        return EventStore(self.events, None, images_dir=self.images, media_mount=self.drive)

    def test_offline_refuses_writes_and_hides_reads(self) -> None:
        store: EventStore = self._store()
        self.assertFalse(store.media_available())
        self.assertFalse(os.path.exists(self.images), "must not create folders on the unmounted mount point")
        with self.assertRaises(EventStoreError):
            store.save_image("a" * 16, "cover", PNG)
        self.assertIsNone(store.read_image("a" * 16, "cover"))

    def test_images_go_to_the_drive_once_mounted(self) -> None:
        self.mounted = True
        store: EventStore = self._store()
        store.save_image("a" * 16, "cover", PNG)
        self.assertTrue(os.path.isfile(os.path.join(self.images, "a" * 16, "cover.png")))
        self.assertEqual(store.read_image("a" * 16, "cover"), PNG)

    def test_legacy_images_move_to_the_drive(self) -> None:
        legacy: str = os.path.join(self.events, "images", "b" * 16)
        os.makedirs(legacy)
        with open(os.path.join(legacy, "cover.png"), "wb") as f:
            f.write(PNG)
        store: EventStore = self._store()
        self.assertTrue(os.path.isfile(os.path.join(legacy, "cover.png")), "stays put while the drive is away")
        self.mounted = True
        self.assertEqual(store.read_image("b" * 16, "cover"), PNG)
        self.assertFalse(os.path.exists(legacy))
        self.assertTrue(os.path.isfile(os.path.join(self.images, "b" * 16, "cover.png")))

    def test_delete_blocked_while_drive_is_away(self) -> None:
        self.mounted = True
        store: EventStore = self._store()
        clean, _ = EventStore.validate(_fields())
        ev: dict = store.create(clean)
        store.save_cover(ev["id"], PNG, JPEG)
        self.mounted = False
        with self.assertRaises(EventStoreError):
            store.delete(ev["id"])
        self.mounted = True
        self.assertEqual(len(store.list_events()), 1, "the event is kept")
        self.assertEqual(store.read_image(ev["id"], "cover"), PNG, "and so is its picture")
        self.assertTrue(store.delete(ev["id"]))
        self.assertFalse(os.path.exists(os.path.join(self.images, ev["id"])))

    def test_media_folders_created_when_drive_appears_late(self) -> None:
        store: EventStore = EventStore(self.events, None, images_dir=self.images, media_mount=self.drive,
                                       extra_dirs=(os.path.join(self.drive, "media", "photos"), os.path.join(self.drive, "media", "videos")))
        self.assertFalse(os.path.exists(os.path.join(self.drive, "media")))
        self.mounted = True
        self.assertTrue(store.media_available())
        for name in ("events", "photos", "videos"):
            self.assertTrue(os.path.isdir(os.path.join(self.drive, "media", name)))

    def test_migration_keeps_original_when_destination_differs(self) -> None:
        legacy: str = os.path.join(self.events, "images", "c" * 16)
        os.makedirs(legacy)
        with open(os.path.join(legacy, "cover.png"), "wb") as f:
            f.write(PNG)
        bad: str = os.path.join(self.images, "c" * 16)
        os.makedirs(bad)
        with open(os.path.join(bad, "cover.png"), "wb") as f:
            f.write(b"x" * len(PNG))
        self.mounted = True
        self._store()
        with open(os.path.join(legacy, "cover.png"), "rb") as f:
            self.assertEqual(f.read(), PNG, "the good original is never deleted")


if __name__ == "__main__":
    unittest.main()
