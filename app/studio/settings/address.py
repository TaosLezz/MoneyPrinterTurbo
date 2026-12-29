"""Where a stored key may be sent. Streamlit-free and FastAPI-free.

Rules (SECURITY_REVIEW S-1, S-2):
- A stored key is never sent over plain http to a public host. Loopback and private-network
  addresses are allowed (a local server), with a quiet note.
- When the host of an address changes while a stored key stays, the save needs the person's
  confirmation of that host (``key_to_new_host``). No DNS lookup happens here.
"""

import ipaddress
from urllib.parse import urlsplit

from app.studio.errors import StudioError


def host_of(url: str) -> str:
    try:
        return (urlsplit((url or "").strip()).hostname or "").lower()
    except ValueError:
        return ""


def is_local(host: str) -> bool:
    if host in ("localhost", "") or host.endswith(".localhost"):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_loopback or ip.is_private or ip.is_link_local


def plain_http_to_public(url: str) -> bool:
    parts = urlsplit((url or "").strip())
    return parts.scheme == "http" and not is_local(parts.hostname or "")


def refuse_plain_http_to_public(url: str) -> None:
    """Raise before a stored key would leave over plain http to a public host."""
    if plain_http_to_public(url):
        raise StudioError(422, "key_over_plain_http",
                          f"Không gửi khóa qua http tới {host_of(url)}. Dùng địa chỉ https.",
                          "Đổi địa chỉ API sang https, hoặc dùng máy chủ trong mạng nội bộ.")
