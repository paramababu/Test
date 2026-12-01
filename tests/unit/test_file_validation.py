import io
import socket

import pytest

from classinsight.core.exceptions import ValidationError
from classinsight.utils import file_validation as fv

MP4_HEAD = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00"
MOV_HEAD = b"\x00\x00\x00\x14ftypqt  \x00\x00\x00\x00"
MKV_HEAD = b"\x1a\x45\xdf\xa3" + b"\x00" * 12


@pytest.mark.parametrize(
    "name,expected",
    [
        ("lesson.mp4", "lesson.mp4"),
        ("../../etc/passwd.mp4", "passwd.mp4"),
        ("C:\\Users\\x\\class 1.mp4", "class 1.mp4"),
        ("a<b>|c.mp4", "a_b__c.mp4"),
        ("ｌｅｓｓｏｎ.mp4", "lesson.mp4"),
    ],
)
def test_sanitize_filename(name, expected):
    assert fv.sanitize_filename(name) == expected


@pytest.mark.parametrize("name", ["", None, "..", "...", "bad\x00.mp4", "/", "dir/.."])
def test_sanitize_rejects_invalid_names(name):
    with pytest.raises(ValidationError):
        fv.sanitize_filename(name)


def test_long_filename_truncated():
    assert len(fv.sanitize_filename("a" * 500 + ".mp4")) == 120


def test_valid_upload(settings):
    assert fv.validate_upload("class.mp4", 1000, MP4_HEAD, settings, "video/mp4") == "class.mp4"


@pytest.mark.parametrize("head", [MOV_HEAD, MKV_HEAD])
def test_other_containers_accepted(settings, head):
    assert fv.validate_upload("x.mov", 10, head, settings)


def test_unsupported_format(settings):
    with pytest.raises(ValidationError, match="Unsupported format"):
        fv.validate_upload("notes.pdf", 1000, MP4_HEAD, settings)


def test_empty_file(settings):
    with pytest.raises(ValidationError, match="empty"):
        fv.validate_upload("a.mp4", 0, b"", settings)


def test_oversized_file(settings):
    with pytest.raises(ValidationError, match="larger than"):
        fv.validate_upload("a.mp4", settings.max_upload_bytes + 1, MP4_HEAD, settings)


def test_invalid_mime(settings):
    with pytest.raises(ValidationError, match="not a supported video type"):
        fv.validate_upload("a.mp4", 10, MP4_HEAD, settings, "application/x-msdownload")


def test_wrong_magic_bytes(settings):
    with pytest.raises(ValidationError, match="not a recognised video"):
        fv.validate_upload("evil.mp4", 10, b"MZ\x90\x00" + b"\x00" * 12, settings, "video/mp4")


def test_sniff_container():
    assert fv.sniff_container(MP4_HEAD) == "mp4"
    assert fv.sniff_container(MOV_HEAD) == "mov"
    assert fv.sniff_container(MKV_HEAD) == "mkv/webm"
    assert fv.sniff_container(b"short") is None


def test_save_stream_writes_fixed_name(settings, tmp_path):
    dest = fv.save_stream(io.BytesIO(MP4_HEAD * 10), str(tmp_path), settings)
    assert dest.endswith("input.video")
    assert (tmp_path / "input.video").stat().st_size == len(MP4_HEAD) * 10


def test_save_stream_enforces_limit(settings, tmp_path):
    settings.max_upload_mb = 1
    with pytest.raises(ValidationError, match="larger than"):
        fv.save_stream(io.BytesIO(b"x" * (2 * 1024 * 1024)), str(tmp_path), settings)


def test_save_stream_empty(settings, tmp_path):
    with pytest.raises(ValidationError, match="empty"):
        fv.save_stream(io.BytesIO(b""), str(tmp_path), settings)


# ---------------------------------------------------------------- URL / SSRF


def resolver(ip):
    return lambda host, port: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]


@pytest.mark.parametrize("url", ["ftp://example.com/a.mp4", "file:///etc/passwd", "javascript:alert(1)", "http://"])
def test_url_bad_scheme(url):
    with pytest.raises(ValidationError):
        fv.validate_url(url, resolver=resolver("93.184.216.34"))


def test_url_with_credentials():
    with pytest.raises(ValidationError, match="credentials"):
        fv.validate_url("https://user:pw@example.com/a.mp4", resolver=resolver("93.184.216.34"))


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.0.0.5", "169.254.169.254", "192.168.1.1", "::1", "0.0.0.0"])
def test_url_private_addresses_blocked(ip):
    with pytest.raises(ValidationError, match="private or internal"):
        fv.validate_url("http://metadata.internal/x", resolver=resolver(ip))


def test_url_public_ok():
    assert (
        fv.validate_url(" https://example.com/a.mp4 ", resolver=resolver("93.184.216.34"))
        == "https://example.com/a.mp4"
    )


def test_url_unresolvable():
    def bad(host, port):
        raise socket.gaierror("nope")

    with pytest.raises(ValidationError, match="resolved"):
        fv.validate_url("https://nope.invalid/a.mp4", resolver=bad)


class FakeResp:
    def __init__(self, status=200, headers=None, body=b""):
        self.status_code = status
        self.headers = headers or {}
        self.raw = io.BytesIO(body)
        self.is_redirect = status in (301, 302)

    def close(self):
        pass


class FakeSession:
    def __init__(self, responses):
        self.responses = responses
        self.urls = []

    def get(self, url, **kw):
        self.urls.append(url)
        return self.responses.pop(0)


def test_download_disabled_by_default(settings, tmp_path):
    with pytest.raises(ValidationError, match="disabled"):
        fv.download_url("https://example.com/a.mp4", str(tmp_path), settings)


def test_download_success(settings, tmp_path, monkeypatch):
    settings.allow_url_input = True
    monkeypatch.setattr(fv, "validate_url", lambda u: u)
    sess = FakeSession([FakeResp(200, {"content-length": "20"}, MP4_HEAD + b"1234")])
    path = fv.download_url("https://example.com/a.mp4", str(tmp_path), settings, session=sess)
    assert open(path, "rb").read().startswith(MP4_HEAD)


def test_download_redirect_to_private_blocked(settings, tmp_path, monkeypatch):
    settings.allow_url_input = True

    def check(url):
        if "169.254" in url:
            raise ValidationError("Links to private or internal addresses are not allowed.")
        return url

    monkeypatch.setattr(fv, "validate_url", check)
    sess = FakeSession([FakeResp(302, {"location": "http://169.254.169.254/latest"})])
    with pytest.raises(ValidationError, match="private"):
        fv.download_url("https://example.com/a.mp4", str(tmp_path), settings, session=sess)


def test_download_http_error_and_size(settings, tmp_path, monkeypatch):
    settings.allow_url_input = True
    monkeypatch.setattr(fv, "validate_url", lambda u: u)
    with pytest.raises(ValidationError, match="could not be downloaded"):
        fv.download_url("https://e.com/a", str(tmp_path), settings, session=FakeSession([FakeResp(404)]))
    big = FakeResp(200, {"content-length": str(settings.max_upload_bytes + 1)})
    with pytest.raises(ValidationError, match="larger"):
        fv.download_url("https://e.com/a", str(tmp_path), settings, session=FakeSession([big]))


def test_download_too_many_redirects(settings, tmp_path, monkeypatch):
    settings.allow_url_input = True
    monkeypatch.setattr(fv, "validate_url", lambda u: u)
    sess = FakeSession([FakeResp(302, {"location": "/again"}) for _ in range(5)])
    with pytest.raises(ValidationError, match="redirected too many"):
        fv.download_url("https://e.com/a", str(tmp_path), settings, session=sess)
