"""Upload and URL validation. Nothing here trusts the client-supplied filename or MIME type."""

from __future__ import annotations

import ipaddress
import os
import re
import socket
import unicodedata
from pathlib import Path
from typing import BinaryIO
from urllib.parse import urlparse

from classinsight.config.settings import Settings
from classinsight.core.exceptions import ValidationError

CHUNK = 1 << 20

# Declared MIME types we accept (browsers vary, so this is only a first filter).
ALLOWED_MIME = {
    "video/mp4",
    "video/quicktime",
    "video/x-matroska",
    "video/webm",
    "video/x-m4v",
    "application/octet-stream",
    "",
}

_SAFE_CHARS = re.compile(r"[^A-Za-z0-9._ -]")


def sanitize_filename(name: str | None) -> str:
    """Return a display-safe base name. Rejects names that are empty or only dots."""
    if not name or "\x00" in name:
        raise ValidationError("The file name is missing or invalid.")
    name = unicodedata.normalize("NFKC", name)
    base = re.split(r"[\\/]", name)[-1]  # drop any directory part, Windows or POSIX
    base = _SAFE_CHARS.sub("_", base).strip(" .")
    if not base or set(base) <= {".", "_"}:
        raise ValidationError("The file name is missing or invalid.")
    return base[:120]


def sniff_container(head: bytes) -> str | None:
    """Identify the container from magic bytes."""
    if len(head) >= 12 and head[4:8] == b"ftyp":
        brand = head[8:12]
        return "mov" if brand == b"qt  " else "mp4"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "mkv/webm"
    return None


def validate_upload(
    filename: str | None, size: int, head: bytes, settings: Settings, declared_mime: str | None = None
) -> str:
    """Validate an upload before it is written to disk. Returns the sanitised name."""
    safe = sanitize_filename(filename)
    ext = Path(safe).suffix.lower()
    if ext not in settings.allowed_extensions:
        allowed = ", ".join(e.lstrip(".").upper() for e in settings.allowed_extensions)
        raise ValidationError(f"Unsupported format '{ext or 'none'}'. Supported: {allowed}.")
    if size <= 0:
        raise ValidationError("The file is empty.")
    if size > settings.max_upload_bytes:
        raise ValidationError(f"The file is larger than the {settings.max_upload_mb} MB limit.")
    if declared_mime is not None and declared_mime.lower() not in ALLOWED_MIME:
        raise ValidationError("The file type is not a supported video type.")
    if sniff_container(head) is None:
        raise ValidationError("The file content is not a recognised video container (MP4/MOV/MKV/WebM).")
    return safe


def save_stream(src: BinaryIO, dest_dir: str, settings: Settings) -> str:
    """Copy an upload stream to a fixed, server-chosen path in chunks, enforcing the size limit."""
    dest = os.path.join(dest_dir, "input.video")
    written = 0
    with open(dest, "wb") as out:
        while chunk := src.read(CHUNK):
            written += len(chunk)
            if written > settings.max_upload_bytes:
                raise ValidationError(f"The file is larger than the {settings.max_upload_mb} MB limit.")
            out.write(chunk)
    if written == 0:
        raise ValidationError("The file is empty.")
    return dest


# ------------------------------------------------------------------ URL input (SSRF-safe)


def _ip_is_public(ip: str) -> bool:
    addr = ipaddress.ip_address(ip)
    return not (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def validate_url(url: str, resolver=socket.getaddrinfo) -> str:
    """Allow only http(s) URLs whose host resolves exclusively to public addresses."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValidationError("Only http(s) links are supported.")
    if parsed.username or parsed.password:
        raise ValidationError("Links with embedded credentials are not allowed.")
    try:
        infos = resolver(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
    except (socket.gaierror, UnicodeError) as e:
        raise ValidationError("The link's host could not be resolved.") from e
    ips = {info[4][0] for info in infos}
    if not ips or not all(_ip_is_public(ip) for ip in ips):
        raise ValidationError("Links to private or internal addresses are not allowed.")
    return url.strip()


def download_url(url: str, dest_dir: str, settings: Settings, session=None) -> str:
    """Download a remote video, re-validating every redirect hop against SSRF rules."""
    import requests

    if not settings.allow_url_input:
        raise ValidationError("Link input is disabled on this server. Please upload the file.")
    sess = session or requests.Session()
    current = validate_url(url)
    for _ in range(5):
        resp = sess.get(current, stream=True, timeout=settings.url_download_timeout_s, allow_redirects=False)
        if resp.is_redirect or resp.status_code in (301, 302, 303, 307, 308):
            nxt = resp.headers.get("location", "")
            resp.close()
            current = validate_url(requests.compat.urljoin(current, nxt))
            continue
        if resp.status_code != 200:
            resp.close()
            raise ValidationError("The link could not be downloaded.")
        length = int(resp.headers.get("content-length") or 0)
        if length > settings.max_upload_bytes:
            resp.close()
            raise ValidationError(f"The file is larger than the {settings.max_upload_mb} MB limit.")
        resp.raw.decode_content = True
        try:
            return save_stream(resp.raw, dest_dir, settings)
        finally:
            resp.close()
    raise ValidationError("The link redirected too many times.")
