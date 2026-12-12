"""Local web page for chordchart: pick an audio file, get a lead sheet.

Run with:  python -m chordlib.web [--port 8000] [--engine btc|simple]

Serves on 127.0.0.1 only, using the standard library. The page sends the chosen
file as the raw request body of POST /chart; the server saves it to a temporary
file (always deleted afterwards), runs analyze() and answers with the HTML of
render_lead_sheet_html(), which the page shows. Analysis errors come back as
plain text and are shown on the page.
"""
import argparse
import os
import re
import sys
import tempfile
import traceback
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer

from chordlib.analysis import analyze
from chordlib.leadsheet import render_lead_sheet_html

HOST = "127.0.0.1"
DEFAULT_PORT = 8000
MAX_UPLOAD_BYTES = 100 * 1024 * 1024  # 100 MB
CHUNK = 1024 * 1024

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>chordchart</title>
<style>
body { font-family: system-ui, sans-serif; margin: 2em auto; max-width: 56em; padding: 0 1em; color: #111; }
h1 { margin: 0 0 0.5em; }
.controls { display: flex; gap: 1em; align-items: center; flex-wrap: wrap; }
button { font-size: 1em; padding: 0.4em 1.2em; }
#status { margin: 1em 0; color: #555; }
#error { margin: 1em 0; color: #a00; white-space: pre-wrap; }
iframe { width: 100%; height: 80vh; border: 1px solid #ccc; display: none; }
</style>
</head>
<body>
<h1>chordchart</h1>
<p>Pick an audio file (mp3, wav, m4a, webm, opus, flac... up to 100 MB). It is analysed
on this computer and deleted afterwards.</p>
<div class="controls">
<input type="file" id="file" accept="audio/*,video/webm,.m4a,.opus,.flac">
<button id="go" type="button">Make chart</button>
</div>
<div id="status"></div>
<div id="error"></div>
<iframe id="sheet" title="Lead sheet" sandbox=""></iframe>
<script>
const MAX_BYTES = __MAX_BYTES__;
const fileInput = document.getElementById("file");
const button = document.getElementById("go");
const statusBox = document.getElementById("status");
const errorBox = document.getElementById("error");
const sheet = document.getElementById("sheet");

function showError(text) {
  errorBox.textContent = text;
  statusBox.textContent = "";
}

button.addEventListener("click", async () => {
  errorBox.textContent = "";
  const file = fileInput.files[0];
  if (!file) { showError("Choose an audio file first."); return; }
  if (file.size > MAX_BYTES) { showError("That file is over 100 MB, which is too large."); return; }
  button.disabled = true;
  sheet.style.display = "none";
  statusBox.textContent = "Analysing " + file.name + "... this can take a minute.";
  try {
    const response = await fetch("/chart", {
      method: "POST",
      headers: {"Content-Type": "application/octet-stream",
                "X-File-Name": encodeURIComponent(file.name)},
      body: file,
    });
    const text = await response.text();
    if (!response.ok) { showError(text || ("Error " + response.status)); return; }
    sheet.srcdoc = text;
    sheet.style.display = "block";
    statusBox.textContent = "";
  } catch (err) {
    showError("Could not reach the chordchart server: " + err);
  } finally {
    button.disabled = false;
  }
});
</script>
</body>
</html>
""".replace("__MAX_BYTES__", str(MAX_UPLOAD_BYTES))


def default_analysis_args(engine="btc"):
    """The analyze() options of the CLI defaults."""
    return argparse.Namespace(
        engine=engine, vocab="full", level="full", separate=False, keep_stems=None,
        smoothing=6.0, min_dur=0.6, beats_per_bar=0, no_bars=False, key=None)


def upload_name(header_value):
    """Base name of the uploaded file from the URL-encoded X-File-Name header."""
    name = urllib.parse.unquote(header_value or "")
    name = name.replace("\\", "/").rsplit("/", 1)[-1].strip()
    return name or "upload"


def safe_suffix(name):
    """The file's extension when it is plain (e.g. '.m4a'), else ''."""
    ext = os.path.splitext(name)[1]
    return ext if re.fullmatch(r"\.[A-Za-z0-9]{1,10}", ext) else ""


class ChartHandler(BaseHTTPRequestHandler):
    """GET / serves the page; POST /chart turns the request body into a lead sheet."""

    server_version = "chordchart"
    protocol_version = "HTTP/1.1"

    def _analysis_args(self):
        args = getattr(self.server, "analysis_args", None)
        return args if args is not None else default_analysis_args()

    def _send(self, status, body, content_type="text/plain; charset=utf-8", close=False):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if close:
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def do_GET(self):
        if urllib.parse.urlsplit(self.path).path in ("/", "/index.html"):
            self._send(HTTPStatus.OK, PAGE, "text/html; charset=utf-8")
        else:
            self._send(HTTPStatus.NOT_FOUND, "Not found.")

    def do_POST(self):
        if urllib.parse.urlsplit(self.path).path != "/chart":
            self._send(HTTPStatus.NOT_FOUND, "Not found.", close=True)
            return
        length_text = self.headers.get("Content-Length")
        if length_text is None:
            self._send(HTTPStatus.LENGTH_REQUIRED, "The upload has no Content-Length.", close=True)
            return
        try:
            length = int(length_text)
            if length < 0:
                raise ValueError
        except ValueError:
            self._send(HTTPStatus.BAD_REQUEST, "Invalid Content-Length.", close=True)
            return
        if length > MAX_UPLOAD_BYTES:
            self._send(HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                       "That file is over 100 MB, which is too large.", close=True)
            return
        if length == 0:
            self._send(HTTPStatus.BAD_REQUEST, "No file was sent.", close=True)
            return

        name = upload_name(self.headers.get("X-File-Name"))
        fd, tmp_path = tempfile.mkstemp(prefix="chordchart-", suffix=safe_suffix(name))
        try:
            with os.fdopen(fd, "wb") as tmp:
                remaining = length
                while remaining > 0:
                    chunk = self.rfile.read(min(CHUNK, remaining))
                    if not chunk:
                        break
                    tmp.write(chunk)
                    remaining -= len(chunk)
            if remaining:
                self._send(HTTPStatus.BAD_REQUEST, "The upload was incomplete.", close=True)
                return
            try:
                result = analyze(tmp_path, self._analysis_args())
                result.title = name
                page = render_lead_sheet_html(result)
            except Exception as exc:  # shown on the page instead of crashing the server
                traceback.print_exc(file=sys.stderr)
                self._send(HTTPStatus.INTERNAL_SERVER_ERROR,
                           "Could not analyse %s: %s" % (name, str(exc) or type(exc).__name__))
                return
            self._send(HTTPStatus.OK, page, "text/html; charset=utf-8")
        finally:
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def make_server(port=DEFAULT_PORT, engine="btc"):
    server = HTTPServer((HOST, port), ChartHandler)
    server.analysis_args = default_analysis_args(engine)
    return server


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m chordlib.web",
                                description="Local web page: audio file -> lead sheet.")
    p.add_argument("--port", type=int, default=DEFAULT_PORT, help="port on 127.0.0.1 (default 8000)")
    p.add_argument("--engine", choices=["btc", "simple"], default="btc",
                   help="btc = transformer model (default); simple = chroma templates, no PyTorch")
    args = p.parse_args(argv)
    server = make_server(args.port, args.engine)
    print("chordchart is running at http://%s:%d/  (Ctrl+C to stop)" % (HOST, server.server_port))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
