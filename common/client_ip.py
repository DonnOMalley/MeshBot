from __future__ import annotations
import ipaddress
from common.constants import _CLIENT_IP_UNKNOWN, _CLOUDFLARE_NETWORKS


class ClientIp:
    """Works out a web visitor's own address when requests arrive through proxies."""

    # region Protected Functions
    @staticmethod
    def _address(text: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
        """Parses *text*, or None when it isn't an IP address."""
        result: ipaddress.IPv4Address | ipaddress.IPv6Address | None = None
        try:
            result = ipaddress.ip_address(text.strip())
        except ValueError:
            pass
        return result
    # endregion Protected Functions

    # region Public Functions
    @staticmethod
    def resolve(remote_addr: str | None, forwarded_for: str, cloudflare_ip: str) -> str:
        """Returns the address to hold a visitor to.

        A header is believed only when the proxy that sets it is the one talking:
        ``X-Forwarded-For`` from the reverse proxy on this computer, and
        ``CF-Connecting-IP`` when that proxy's own peer is Cloudflare. Anyone
        else could put whatever they like in them.

        Args:
            remote_addr: Address of whoever opened the connection to the bot.
            forwarded_for: The ``X-Forwarded-For`` header, or "".
            cloudflare_ip: The ``CF-Connecting-IP`` header, or "".

        Returns:
            The visitor's IP address, or a placeholder when there is none.
        """
        result: str = remote_addr or _CLIENT_IP_UNKNOWN
        connection = ClientIp._address(result)
        if connection is not None and connection.is_loopback:
            peer = ClientIp._address(forwarded_for.split(",")[-1])
            if peer is not None:
                result = str(peer)
                visitor = ClientIp._address(cloudflare_ip)
                if visitor is not None and any(peer in ipaddress.ip_network(n) for n in _CLOUDFLARE_NETWORKS):
                    result = str(visitor)
        return result
    # endregion Public Functions
