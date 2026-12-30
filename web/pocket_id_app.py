"""One application registered in Pocket ID, and where its sign-in lives in MeshBot."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PocketIdApp:
    """What tells one Pocket ID sign-in apart from another.

    The Drive and the main MeshBot site are separate Pocket ID clients, each
    with its own config keys, callback address, host name and browser session.

    Attributes:
        client_id_key: Config file key holding the client ID.
        client_secret_key: Config file key holding the client secret.
        host: The only host name this sign-in runs on.
        login_path: Path that starts the sign-in.
        callback_path: Path Pocket ID sends the browser back to.
        session_key: Session cookie key for a signed-in user.
        pending_key: Session cookie key for a sign-in in progress.
        default_next: Page to open when the sign-in was not started from one.
        off_path: Where the login path goes while the client is not set up.
        elsewhere_url: Where the login path goes on any other host name.
        title: Heading of the page shown when a sign-in fails.
        text: Explanation on that page.
        page_id: That page's ``active_page`` name.
        scopes: What the sign-in asks Pocket ID for.
        signed_out_url: Where signing out ends up.
    """

    client_id_key: str
    client_secret_key: str
    host: str
    login_path: str
    callback_path: str
    session_key: str
    pending_key: str
    default_next: str
    off_path: str
    elsewhere_url: str
    title: str
    text: str
    page_id: str
    scopes: str
    signed_out_url: str
