"""Signs a browser in through Pocket ID (OpenID Connect, authorization code with PKCE)."""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import time
from urllib.parse import urlencode

import requests

from common.constants import (
    _POCKET_ID_DISCOVERY_SUFFIX,
    _POCKET_ID_LOG_FAILED,
    _POCKET_ID_TIMEOUT_SECONDS,
)


class PocketIdClient:
    """Builds the sign-in address and turns the returned code into the user's claims.

    The ID token comes straight from Pocket ID's token endpoint over HTTPS,
    with the client secret, so TLS vouches for it (OpenID Connect Core
    3.1.3.7) and its signature is not checked again. Its issuer, audience,
    expiry and nonce are.
    """

    # region Protected Variables
    _issuer: str
    _client_id: str
    _client_secret: str
    _redirect_uri: str
    _scopes: str
    # endregion Protected Variables

    # region Constructor
    def __init__(self, issuer: str, client_id: str, client_secret: str, redirect_uri: str, scopes: str) -> None:
        """Keeps the client's settings.

        Args:
            issuer: Pocket ID's public address, with no trailing slash.
            client_id: The client's ID in Pocket ID.
            client_secret: The client's secret.
            redirect_uri: The callback address registered for the client.
            scopes: Space-separated scopes to ask for.
        """
        self._issuer = issuer
        self._client_id = client_id
        self._client_secret = client_secret
        self._redirect_uri = redirect_uri
        self._scopes = scopes
    # endregion Constructor

    # region Public Methods
    def authorization_url(self, state: str, nonce: str, verifier: str, prompt: str = "") -> str | None:
        """The Pocket ID address to send the browser to.

        Args:
            state: Random value Pocket ID hands back, tying the answer to this browser.
            nonce: Random value that must appear in the ID token.
            verifier: The PKCE code verifier kept for the token request.
            prompt: OpenID Connect ``prompt`` value; blank to leave it out.

        Returns:
            The address, or None when Pocket ID can't be reached.
        """
        result: str | None = None
        try:
            endpoint: str = str(self._discovery()["authorization_endpoint"])
            digest: bytes = hashlib.sha256(verifier.encode("ascii")).digest()
            query: dict[str, str] = {
                "response_type": "code",
                "client_id": self._client_id,
                "redirect_uri": self._redirect_uri,
                "scope": self._scopes,
                "state": state,
                "nonce": nonce,
                "code_challenge": base64.urlsafe_b64encode(digest).decode("ascii").rstrip("="),
                "code_challenge_method": "S256",
            }
            if prompt:
                query["prompt"] = prompt
            result = endpoint + "?" + urlencode(query)
        except (requests.RequestException, ValueError, KeyError) as error:
            logging.warning(_POCKET_ID_LOG_FAILED.format(error=error))
        return result

    def claims(self, code: str, verifier: str, nonce: str) -> dict[str, object] | None:
        """Exchanges *code* for the signed-in user's claims.

        Args:
            code: The authorization code from the callback.
            verifier: The PKCE code verifier used for this sign-in.
            nonce: The nonce sent for this sign-in.

        Returns:
            The claims; None when the sign-in can't be trusted.
        """
        result: dict[str, object] | None = None
        try:
            result = self._exchange(code, verifier, nonce)[1]
        except (requests.RequestException, ValueError, KeyError, TypeError) as error:
            logging.warning(_POCKET_ID_LOG_FAILED.format(error=error))
        return result

    def sign_out_url(self, code: str, verifier: str, nonce: str, return_url: str) -> str | None:
        """The address that ends the browser's Pocket ID session and comes back.

        Args:
            code: The authorization code from a silent request's callback.
            verifier: The PKCE code verifier used for that request.
            nonce: The nonce sent with it.
            return_url: Where Pocket ID sends the browser afterwards. It must be
                one of the client's logout callback URLs.

        Returns:
            The address; None when the code can't be trusted or Pocket ID can't
            be reached.
        """
        result: str | None = None
        try:
            token: str = self._exchange(code, verifier, nonce)[0]
            endpoint: str = str(self._discovery()["end_session_endpoint"])
            query: dict[str, str] = {
                "id_token_hint": token,
                "client_id": self._client_id,
                "post_logout_redirect_uri": return_url,
            }
            result = endpoint + "?" + urlencode(query)
        except (requests.RequestException, ValueError, KeyError, TypeError) as error:
            logging.warning(_POCKET_ID_LOG_FAILED.format(error=error))
        return result
    # endregion Public Methods

    # region Protected Methods
    def _exchange(self, code: str, verifier: str, nonce: str) -> tuple[str, dict[str, object]]:
        """Trades *code* for a checked ID token and its claims; raises when it can't."""
        reply: requests.Response = requests.post(
            str(self._discovery()["token_endpoint"]),
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": self._redirect_uri,
                "client_id": self._client_id,
                "client_secret": self._client_secret,
                "code_verifier": verifier,
            },
            timeout=_POCKET_ID_TIMEOUT_SECONDS,
        )
        reply.raise_for_status()
        tokens: dict[str, object] = reply.json()
        token: str = str(tokens["id_token"])
        claims: dict[str, object] = self._payload(token)
        self._check(claims, nonce)
        return token, claims

    def _discovery(self) -> dict[str, object]:
        """Pocket ID's published endpoints."""
        reply: requests.Response = requests.get(
            self._issuer + _POCKET_ID_DISCOVERY_SUFFIX, timeout=_POCKET_ID_TIMEOUT_SECONDS
        )
        reply.raise_for_status()
        document: dict[str, object] = reply.json()
        return document

    @staticmethod
    def _payload(token: str) -> dict[str, object]:
        """The claims inside a JWT; raises ``ValueError`` when it isn't one."""
        parts: list[str] = token.split(".")
        if len(parts) != 3:
            raise ValueError("the ID token is not a JWT")
        padded: str = parts[1] + "=" * (-len(parts[1]) % 4)
        claims: object = json.loads(base64.urlsafe_b64decode(padded))
        if not isinstance(claims, dict):
            raise ValueError("the ID token holds no claims")
        return claims

    def _check(self, claims: dict[str, object], nonce: str) -> None:
        """Raises ``ValueError`` unless the ID token is for this client and this sign-in."""
        audience: object = claims.get("aud")
        audiences: list[object] = audience if isinstance(audience, list) else [audience]
        if claims.get("iss") != self._issuer:
            raise ValueError("wrong issuer")
        if self._client_id not in audiences:
            raise ValueError("wrong audience")
        expiry: object = claims.get("exp")
        if not isinstance(expiry, (int, float)) or expiry <= time.time():
            raise ValueError("the ID token has expired")
        if claims.get("nonce") != nonce:
            raise ValueError("wrong nonce")

    # endregion Protected Methods
