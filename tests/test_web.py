"""Unit tests for chordlib.web: the request handler runs on a fake socket with
analyze() mocked, so no audio, model weights or network are needed."""
import contextlib
import io
import os
import types
import unittest
import urllib.parse
from unittest import mock

from chordlib import web
from chordlib.analysis import AnalysisResult
from chordlib.audio import AudioDecodeError


def make_result():
    return AnalysisResult(
        title="ignored.tmp", engine="simple chroma templates (major/minor)",
        length=4.0, tempo=120.0, beats_per_bar=4, key="C",
        bars=[0.0, 2.0, 4.0], segments=[(0.0, 2.0, "C"), (2.0, 4.0, "G")],
        raw_segments=[(0.0, 4.0, "C")])


class FakeSocket:
    def __init__(self, request_bytes):
        self._request = request_bytes
        self.sent = bytearray()

    def makefile(self, mode, *_args, **_kwargs):
        return io.BytesIO(self._request)

    def sendall(self, data):
        self.sent += data

    def settimeout(self, _value):
        pass


def request(method, path, body=b"", headers=None):
    """Run one request through ChartHandler; returns (status, headers dict, body bytes)."""
    lines = ["%s %s HTTP/1.1" % (method, path), "Host: 127.0.0.1"]
    for k, v in (headers or {}).items():
        lines.append("%s: %s" % (k, v))
    raw = ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1") + body
    sock = FakeSocket(raw)
    server = types.SimpleNamespace(analysis_args=web.default_analysis_args("simple"))
    with contextlib.redirect_stderr(io.StringIO()):
        web.ChartHandler(sock, ("127.0.0.1", 50000), server)
    head, _, payload = bytes(sock.sent).partition(b"\r\n\r\n")
    head_lines = head.decode("latin-1").split("\r\n")
    status = int(head_lines[0].split()[1])
    hdrs = {}
    for line in head_lines[1:]:
        k, _, v = line.partition(":")
        hdrs[k.strip().lower()] = v.strip()
    return status, hdrs, payload


def upload(body, name="My Song.mp3", **extra_headers):
    headers = {"Content-Length": str(len(body)),
               "Content-Type": "application/octet-stream",
               "X-File-Name": urllib.parse.quote(name)}
    headers.update(extra_headers)
    return request("POST", "/chart", body, headers)


class PageTests(unittest.TestCase):
    def test_index_page_has_file_picker_button_and_fetch(self):
        status, hdrs, body = request("GET", "/")
        page = body.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertTrue(hdrs["content-type"].startswith("text/html"))
        self.assertEqual(int(hdrs["content-length"]), len(body))
        self.assertIn('type="file"', page)
        self.assertIn("Make chart", page)
        self.assertIn('fetch("/chart"', page)
        self.assertIn("body: file", page)
        self.assertIn("const MAX_BYTES = %d;" % web.MAX_UPLOAD_BYTES, page)
        self.assertNotIn("http://", page)
        self.assertNotIn("https://", page)

    def test_unknown_path_is_404(self):
        self.assertEqual(request("GET", "/nope")[0], 404)
        self.assertEqual(request("POST", "/nope", b"x", {"Content-Length": "1"})[0], 404)


class ChartTests(unittest.TestCase):
    def test_upload_returns_lead_sheet_and_deletes_temp_file(self):
        seen = {}

        def fake_analyze(path, args):
            seen["path"] = path
            seen["args"] = args
            with open(path, "rb") as f:
                seen["data"] = f.read()
            return make_result()

        with mock.patch.object(web, "analyze", side_effect=fake_analyze):
            status, hdrs, body = upload(b"\x00fake audio bytes\xff", name="My <Song>.m4a")
        page = body.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertTrue(hdrs["content-type"].startswith("text/html"))
        self.assertEqual(seen["data"], b"\x00fake audio bytes\xff")
        self.assertTrue(seen["path"].endswith(".m4a"))
        self.assertEqual(seen["args"].engine, "simple")
        self.assertFalse(os.path.exists(seen["path"]))
        self.assertIn("<h1>My &lt;Song&gt;</h1>", page)
        self.assertIn("<b>G</b>", page)

    def test_analysis_error_is_shown_and_temp_file_deleted(self):
        seen = {}

        def failing_analyze(path, args):
            seen["path"] = path
            raise AudioDecodeError("could not decode the file")

        with mock.patch.object(web, "analyze", side_effect=failing_analyze):
            status, hdrs, body = upload(b"not audio", name="bad.wav")
        self.assertEqual(status, 500)
        self.assertTrue(hdrs["content-type"].startswith("text/plain"))
        self.assertIn("could not decode the file", body.decode("utf-8"))
        self.assertIn("bad.wav", body.decode("utf-8"))
        self.assertFalse(os.path.exists(seen["path"]))

    def test_render_error_also_deletes_temp_file(self):
        seen = {}

        def fake_analyze(path, args):
            seen["path"] = path
            return make_result()

        with mock.patch.object(web, "analyze", side_effect=fake_analyze), \
                mock.patch.object(web, "render_lead_sheet_html", side_effect=ValueError("boom")):
            status, _, body = upload(b"abc")
        self.assertEqual(status, 500)
        self.assertIn("boom", body.decode("utf-8"))
        self.assertFalse(os.path.exists(seen["path"]))

    def test_rejects_files_over_100_mb_without_analysing(self):
        with mock.patch.object(web, "analyze") as analyze, \
                mock.patch.object(web.tempfile, "mkstemp") as mkstemp:
            status, hdrs, body = request("POST", "/chart", b"",
                                         {"Content-Length": str(100 * 1024 * 1024 + 1)})
        self.assertEqual(status, 413)
        self.assertIn("100 MB", body.decode("utf-8"))
        self.assertEqual(hdrs.get("connection"), "close")
        analyze.assert_not_called()
        mkstemp.assert_not_called()

    def test_exactly_100_mb_is_not_rejected_as_too_large(self):
        # the declared size passes the limit; the short body then fails as incomplete
        with mock.patch.object(web, "analyze") as analyze:
            status, _, body = request("POST", "/chart", b"abc",
                                      {"Content-Length": str(100 * 1024 * 1024)})
        self.assertEqual(status, 400)
        self.assertIn("incomplete", body.decode("utf-8"))
        analyze.assert_not_called()

    def test_missing_empty_or_bad_length(self):
        with mock.patch.object(web, "analyze") as analyze:
            self.assertEqual(request("POST", "/chart")[0], 411)
            self.assertEqual(request("POST", "/chart", b"", {"Content-Length": "0"})[0], 400)
            self.assertEqual(request("POST", "/chart", b"", {"Content-Length": "abc"})[0], 400)
            self.assertEqual(request("POST", "/chart", b"", {"Content-Length": "-5"})[0], 400)
        analyze.assert_not_called()

    def test_incomplete_upload_is_rejected_and_deleted(self):
        made = []
        real_mkstemp = web.tempfile.mkstemp

        def tracking_mkstemp(*a, **kw):
            fd, path = real_mkstemp(*a, **kw)
            made.append(path)
            return fd, path

        with mock.patch.object(web, "analyze") as analyze, \
                mock.patch.object(web.tempfile, "mkstemp", side_effect=tracking_mkstemp):
            status, _, _ = request("POST", "/chart", b"abc", {"Content-Length": "10"})
        self.assertEqual(status, 400)
        analyze.assert_not_called()
        self.assertEqual(len(made), 1)
        self.assertFalse(os.path.exists(made[0]))


class HelperTests(unittest.TestCase):
    def test_upload_name(self):
        self.assertEqual(web.upload_name(urllib.parse.quote("C:\\music\\Song é.mp3")), "Song é.mp3")
        self.assertEqual(web.upload_name("..%2F..%2Fetc%2Fpasswd"), "passwd")
        self.assertEqual(web.upload_name(None), "upload")

    def test_safe_suffix(self):
        self.assertEqual(web.safe_suffix("a.flac"), ".flac")
        self.assertEqual(web.safe_suffix("noext"), "")
        self.assertEqual(web.safe_suffix("weird.m 4a"), "")

    def test_make_server_binds_localhost(self):
        server = web.make_server(port=0, engine="simple")
        try:
            self.assertEqual(server.server_address[0], "127.0.0.1")
            self.assertEqual(server.analysis_args.engine, "simple")
        finally:
            server.server_close()


if __name__ == "__main__":
    unittest.main()
