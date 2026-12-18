"""Unit tests for chordlib.web: the request handler runs on a fake socket with
analyze() mocked, so no audio, model weights or network are needed."""
import contextlib
import io
import json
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


def request(method, path, body=b"", headers=None, server=None):
    """Run one request through ChartHandler; returns (status, headers dict, body bytes)."""
    lines = ["%s %s HTTP/1.1" % (method, path), "Host: 127.0.0.1"]
    for k, v in (headers or {}).items():
        lines.append("%s: %s" % (k, v))
    raw = ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1") + body
    sock = FakeSocket(raw)
    if server is None:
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


def upload(body, name="My Song.mp3", query="", server=None, **extra_headers):
    headers = {"Content-Length": str(len(body)),
               "Content-Type": "application/octet-stream",
               "X-File-Name": urllib.parse.quote(name)}
    headers.update(extra_headers)
    return request("POST", "/chart" + ("?" + query if query else ""), body, headers, server)


def public_server(max_bytes=web.MAX_UPLOAD_BYTES, max_jobs=1):
    """A stand-in for make_server(..., public=True) without opening a socket."""
    return types.SimpleNamespace(
        analysis_args=web.default_analysis_args("simple"), public=True,
        max_upload_bytes=max_bytes, jobs=web.threading.BoundedSemaphore(max_jobs),
        request_timeout=web.PUBLIC_TIMEOUT)


class PageTests(unittest.TestCase):
    def test_index_page_has_file_picker_button_and_fetch(self):
        status, hdrs, body = request("GET", "/")
        page = body.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertTrue(hdrs["content-type"].startswith("text/html"))
        self.assertEqual(int(hdrs["content-length"]), len(body))
        self.assertIn('type="file"', page)
        self.assertIn("Make chart", page)
        self.assertIn('fetch("/chart?" + params.toString()', page)
        self.assertIn("body: file", page)
        self.assertIn("const MAX_BYTES = %d;" % web.MAX_UPLOAD_BYTES, page)
        self.assertNotIn("http://", page)
        self.assertNotIn("https://", page)

    def test_page_uses_clement_theme_served_locally(self):
        page = request("GET", "/")[2].decode("utf-8")
        self.assertIn('<script src="/clement.js"></script>', page)
        self.assertIn('Clement.init({theme: "calm"})', page)
        self.assertIn('Clement.picker(document.getElementById("picker"))', page)
        self.assertIn('class="cl-btn"', page)
        self.assertIn("Clement.tokens(", page)

    def test_page_shows_progress_bar_while_preparing(self):
        page = request("GET", "/")[2].decode("utf-8")
        status_box = page.index('<div id="status">')
        bar = page.index('role="progressbar"')
        # The bar sits below the status text, inside the status box that the
        # page shows while the lead sheet is being prepared.
        self.assertLess(page.index('id="statusText"'), bar)
        self.assertLess(status_box, bar)
        self.assertIn('aria-label="Preparing the lead sheet"', page)
        self.assertIn('id="elapsed"', page)
        self.assertIn("@media (prefers-reduced-motion: reduce)", page)
        self.assertNotIn("cl-spinner", page)

    def test_page_shows_time_taken_beside_the_heading(self):
        page = request("GET", "/")[2].decode("utf-8")
        head = page.index('<div class="card-head"><h1>Make a lead sheet</h1>')
        took = page.index('<span id="took"')
        self.assertLess(head, took)
        self.assertLess(took, page.index("</div>", head) + 1)
        self.assertIn('"Made in " + seconds.toFixed(1) + " s"', page)
        self.assertIn(".card-head { display: flex; justify-content: space-between;", page)

    def test_clement_script_is_served(self):
        status, hdrs, body = request("GET", "/clement.js")
        self.assertEqual(status, 200)
        self.assertTrue(hdrs["content-type"].startswith("text/javascript"))
        self.assertEqual(int(hdrs["content-length"]), len(body))
        self.assertIn(b"Clement", body)
        self.assertIn(b"calm", body)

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

    def test_system_exit_from_analysis_is_an_error_not_a_crash(self):
        seen = {}

        def fake_analyze(path, args):
            seen["path"] = path
            seen["separate"] = args.separate
            raise SystemExit("Demucs is not installed. Run:  pip install -r requirements-separation.txt")

        with mock.patch.object(web, "analyze", side_effect=fake_analyze):
            status, _, body = upload(b"data", query="separate=1")
        self.assertEqual(status, 500)
        self.assertTrue(seen["separate"])
        self.assertIn("Demucs is not installed", body.decode("utf-8"))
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


class SettingsTests(unittest.TestCase):
    def test_every_cli_option_is_on_the_page(self):
        cli = {a.dest for a in web.build_parser()._actions} - web.NOT_ON_PAGE
        on_page = {dest for _, fields in web.SETTINGS for dest, _ in fields}
        self.assertEqual(on_page, cli)
        page = request("GET", "/")[2].decode("utf-8")
        for dest in cli:
            self.assertIn('name="%s"' % dest, page)
        self.assertNotIn('name="out_dir"', page)

    def test_settings_left_pane_and_chords_center_pane(self):
        page = web.render_page()
        aside = page[page.index('<aside id="settings"'):page.index("</aside>")]
        center = page[page.index('<main id="center">'):page.index("</main>")]
        self.assertIn('<form id="options"', aside)
        self.assertIn('id="reset"', aside)
        self.assertIn('name="capo"', aside)
        self.assertIn('id="file"', center)
        self.assertIn('<iframe id="sheet"', center)
        self.assertIn('id="downloads"', center)
        self.assertLess(page.index("<aside"), page.index("<main"))  # left, then center

    def test_page_preselects_the_server_engine(self):
        page = web.render_page("simple")
        self.assertIn('<option value="simple" selected>', page)
        self.assertIn('data-default="simple"', page)

    def test_defaults_match_the_cli(self):
        args = web.parse_settings("", "btc")
        cli = web.build_parser().parse_args(["x"])
        for dest in vars(args):
            if dest != "out_dir":
                self.assertEqual(getattr(args, dest), getattr(cli, dest), dest)
        self.assertIsNone(args.out_dir)

    def test_settings_are_parsed_like_cli_options(self):
        args = web.parse_settings(
            "engine=simple&vocab=majmin&level=beginner&smoothing=9&min_dur=1.5"
            "&beats-per-bar=3&bars_per_line=2&no_bars=0&key=Bb&transpose=-2&capo=3"
            "&numbers=1&compact=on&json=true&chordpro=yes&separate=&keep_stems=&format=bundle",
            "btc")
        self.assertEqual((args.engine, args.vocab, args.level), ("simple", "majmin", "beginner"))
        self.assertEqual((args.smoothing, args.min_dur), (9.0, 1.5))
        self.assertEqual((args.beats_per_bar, args.bars_per_line, args.no_bars), (3, 2, False))
        self.assertEqual((args.key, args.transpose, args.capo), ("Bb", -2, 3))
        self.assertTrue(args.numbers and args.compact and args.json and args.chordpro)
        self.assertFalse(args.separate)
        self.assertIsNone(args.keep_stems)

    def test_invalid_settings_raise_with_the_parser_message(self):
        for query, words in [("capo=12", "between 0 and 11"), ("key=H", "invalid key"),
                             ("engine=fast", "invalid choice"), ("out_dir=x", "unknown setting"),
                             ("audio=x", "unknown setting"), ("numbers=maybe", "use 1 or 0"),
                             ("capo=1&capo=2", "given twice"), ("smoothing=-1", "at least 0")]:
            with self.assertRaises(web.OptionError) as ctx:
                web.parse_settings(query)
            self.assertIn(words, str(ctx.exception), query)

    def test_invalid_setting_is_400_without_analysing(self):
        with mock.patch.object(web, "analyze") as analyze:
            status, hdrs, body = upload(b"data", query="capo=99")
        self.assertEqual(status, 400)
        self.assertIn("Invalid setting", body.decode("utf-8"))
        self.assertIn("between 0 and 11", body.decode("utf-8"))
        analyze.assert_not_called()

    def test_settings_reach_analysis_and_lead_sheet(self):
        seen = {}

        def fake_analyze(path, args):
            seen["args"] = args
            return make_result()

        with mock.patch.object(web, "analyze", side_effect=fake_analyze):
            status, _, body = upload(b"data", query="capo=2&numbers=1&engine=btc")
        page = body.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertEqual((seen["args"].capo, seen["args"].engine), (2, "btc"))
        self.assertIn("Capo: <b>2 (shapes in Bb)</b>", page)   # C sounding = Bb shapes
        self.assertIn('<div class="nashville">5</div>', page)

    def test_bundle_returns_sheet_files_and_notes(self):
        result = make_result()
        result.notes = ["PyTorch not installed: falling back to the simple engine."]
        with mock.patch.object(web, "analyze", return_value=result):
            status, hdrs, body = upload(b"data", name="Song.wav",
                                        query="format=bundle&json=1&chordpro=1")
        self.assertEqual(status, 200)
        self.assertTrue(hdrs["content-type"].startswith("application/json"))
        data = json.loads(body.decode("utf-8"))
        self.assertIn("<h1>Song</h1>", data["sheet"])
        names = [f["name"] for f in data["files"]]
        self.assertEqual(names, ["Song.leadsheet.html", "Song.chords.txt", "Song.lab",
                                 "Song.chords.csv", "Song.chords.json", "Song.cho"])
        self.assertEqual(data["files"][0]["text"], data["sheet"])
        self.assertIn("CHORD CHART  -  Song.wav", data["files"][1]["text"])
        self.assertIn("{title: Song}", data["files"][5]["text"])
        self.assertEqual(data["notes"], result.notes)

    def test_bundle_without_extras_has_the_default_files(self):
        with mock.patch.object(web, "analyze", return_value=make_result()):
            body = upload(b"data", name="Song.wav", query="format=bundle")[2]
        names = [f["name"] for f in json.loads(body.decode("utf-8"))["files"]]
        self.assertEqual(names, ["Song.leadsheet.html", "Song.chords.txt", "Song.lab",
                                 "Song.chords.csv"])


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

    def test_idle_open_connection_does_not_block_other_requests(self):
        import http.client
        import socket
        import threading
        server = web.make_server(port=0, engine="simple")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        port = server.server_address[1]
        idle = socket.create_connection(("127.0.0.1", port), timeout=5)  # like a browser tab
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/clement.js")
            response = conn.getresponse()
            self.assertEqual(response.status, 200)
            response.read()
            conn.close()
        finally:
            idle.close()
            server.shutdown()
            server.server_close()
            thread.join(5)


class PublicModeTests(unittest.TestCase):
    """--public: the settings for hosting the page on the internet."""

    def test_public_page_hides_server_side_settings_and_says_where_files_go(self):
        status, _, body = request("GET", "/", server=public_server(max_bytes=50 * 1024 * 1024))
        page = body.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertNotIn('name="separate"', page)
        self.assertNotIn('name="keep_stems"', page)
        self.assertIn('name="capo"', page)
        self.assertIn(web.WHERE_PUBLIC, page)
        self.assertNotIn("on this computer", page)
        self.assertIn("up to 50 MB", page)
        self.assertIn("const MAX_BYTES = %d;" % (50 * 1024 * 1024), page)

    def test_local_page_is_unchanged(self):
        page = request("GET", "/")[2].decode("utf-8")
        self.assertIn('name="separate"', page)
        self.assertIn('name="keep_stems"', page)
        self.assertIn(web.WHERE_LOCAL, page)
        self.assertIn("up to 100 MB", page)

    def test_public_rejects_hidden_settings_without_analysing(self):
        for query in ("separate=1", "keep_stems=/tmp/x", "keep-stems=x"):
            with mock.patch.object(web, "analyze") as analyze:
                status, _, body = upload(b"data", query=query, server=public_server())
            self.assertEqual(status, 400, query)
            self.assertIn("unknown setting", body.decode("utf-8"))
            analyze.assert_not_called()
        with self.assertRaises(web.OptionError):
            web.parse_settings("separate=1", public=True)
        self.assertTrue(web.parse_settings("separate=1").separate)

    def test_public_analysis_never_separates_or_keeps_stems(self):
        seen = {}

        def fake_analyze(path, args):
            seen["args"] = args
            return make_result()

        with mock.patch.object(web, "analyze", side_effect=fake_analyze):
            status, _, _ = upload(b"data", query="capo=2", server=public_server())
        self.assertEqual(status, 200)
        self.assertFalse(seen["args"].separate)
        self.assertIsNone(seen["args"].keep_stems)
        self.assertEqual(seen["args"].capo, 2)

    def test_upload_limit_follows_the_server(self):
        limit = int(1.5 * 1024 * 1024)
        server = public_server(max_bytes=limit)
        with mock.patch.object(web, "analyze") as analyze:
            status, _, body = request("POST", "/chart", b"",
                                      {"Content-Length": str(limit + 1)}, server)
        self.assertEqual(status, 413)
        self.assertIn("over 1.5 MB", body.decode("utf-8"))
        analyze.assert_not_called()

    def test_busy_server_answers_503_and_frees_the_slot_afterwards(self):
        server = public_server(max_jobs=1)
        server.jobs.acquire()  # another upload is being analysed
        with mock.patch.object(web, "analyze") as analyze:
            status, hdrs, body = upload(b"data", server=server)
        self.assertEqual(status, 503)
        self.assertEqual(hdrs.get("retry-after"), "30")
        self.assertIn("busy", body.decode("utf-8"))
        analyze.assert_not_called()
        server.jobs.release()
        with mock.patch.object(web, "analyze", side_effect=AudioDecodeError("bad")):
            self.assertEqual(upload(b"data", server=server)[0], 500)
        # the failed analysis gave its slot back
        self.assertTrue(server.jobs.acquire(blocking=False))

    def test_make_server_needs_public_for_other_hosts(self):
        with self.assertRaises(ValueError):
            web.make_server(port=0, engine="simple", host="0.0.0.0")
        server = web.make_server(port=0, engine="simple", public=True, max_bytes=1024)
        try:
            self.assertTrue(server.public)
            self.assertEqual(server.max_upload_bytes, 1024)
            self.assertEqual(server.request_timeout, web.PUBLIC_TIMEOUT)
            self.assertIsNotNone(server.jobs)
        finally:
            server.server_close()
        local = web.make_server(port=0, engine="simple")
        try:
            self.assertFalse(local.public)
            self.assertIsNone(local.jobs)
            self.assertIsNone(local.request_timeout)
        finally:
            local.server_close()

    def test_refused_upload_still_gets_its_message_over_a_real_socket(self):
        # The server reads and drops the body before answering, so the client
        # sees the 400 text instead of a connection reset.
        import http.client
        import threading
        server = web.make_server(port=0, engine="simple", public=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
            with contextlib.redirect_stderr(io.StringIO()):
                conn.request("POST", "/chart?separate=1", body=b"\x00" * (3 * 1024 * 1024),
                             headers={"Content-Type": "application/octet-stream"})
                response = conn.getresponse()
                text = response.read().decode("utf-8")
            conn.close()
            self.assertEqual(response.status, 400)
            self.assertIn("unknown setting: separate", text)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(5)

    def test_main_refuses_other_hosts_without_public(self):
        with contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
            web.main(["--host", "0.0.0.0", "--port", "0"])
        self.assertIn("--public", err.getvalue())

    def test_port_comes_from_the_environment(self):
        with mock.patch.dict(os.environ, {"PORT": "7860"}):
            self.assertEqual(web._default_port(), 7860)
        with mock.patch.dict(os.environ, {"PORT": "abc"}):
            self.assertEqual(web._default_port(), web.DEFAULT_PORT)
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(web._default_port(), web.DEFAULT_PORT)


if __name__ == "__main__":
    unittest.main()
