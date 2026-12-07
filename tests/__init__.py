

# Keep every test off the real external drive: event pictures stay inside each test's own data folder.
import os as _os  # noqa: E402

from web.web_server import WebServer as _WebServer  # noqa: E402


def _test_media_location(self, data_dir: str) -> tuple[str | None, str]:
    return None, _os.path.join(data_dir, "Events", "images")


_WebServer._events_media_location = _test_media_location
