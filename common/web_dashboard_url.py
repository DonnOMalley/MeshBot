from __future__ import annotations

from common.constants import (
    _URL_SCHEME_SEPARATOR,
    _URL_PATH_SEPARATOR,
    _WEB_DASHBOARD_URL,
)


def build_web_dashboard_url(host: str, port: int) -> str:
    """Builds the public web dashboard URL shared on the mesh and in the console.

    A ``WebUrl`` that already holds a scheme (for example
    ``https://www.example.com/mesh``) is a full public address, usually behind a
    reverse proxy, so it is used as given and no port is added. A bare host name
    becomes ``http://host:port``.

    Args:
        host: The configured ``WebUrl`` (a host name or a full URL).
        port: The port the dashboard listens on.

    Returns:
        The dashboard URL without a trailing slash.
    """
    result: str
    cleaned_host: str = host.strip()

    if _URL_SCHEME_SEPARATOR in cleaned_host:
        result = cleaned_host.rstrip(_URL_PATH_SEPARATOR)
    else:
        result = _WEB_DASHBOARD_URL.format(host=cleaned_host, port=port)

    return result
