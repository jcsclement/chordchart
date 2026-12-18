"""Local web page for chordchart: pick an audio file, get a lead sheet.

Run with:  python -m chordlib.web [--port 8000] [--engine btc|simple]
Hosted:    python -m chordlib.web --public --host 0.0.0.0 [--max-mb 50] [--max-jobs 1]

Serves on 127.0.0.1 by default, using the standard library. Any other address
needs --public, which makes the page safe to put on the internet: the settings
that touch the server's disk or run Demucs (separate, keep_stems) are removed,
only --max-jobs analyses run at once (others get 503), the upload limit is
--max-mb and idle connections time out. The page sends the chosen
file as the raw request body of POST /chart; the server saves it to a temporary
file (always deleted afterwards), runs analyze() and answers with the HTML of
render_lead_sheet_html(), which the page shows. Analysis errors come back as
plain text and are shown on the page.

Settings: every chordchart.py option except the audio files and --out-dir can
be sent as a query parameter of POST /chart, named like the option without the
leading dashes (capo=2, beats_per_bar=3, numbers=1...). The CLI's own parser
checks them, so limits and defaults are the same; an invalid value is a 400
with the parser's message. With format=bundle the answer is JSON instead:
{"sheet": lead sheet HTML, "files": [{"name", "text"}...], "notes": [...]},
the files being the lead sheet plus the ones the CLI would write.
"""
import argparse
import html
import json
import os
import re
import sys
import tempfile
import threading
import traceback
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from chordlib.analysis import analyze
from chordlib.leadsheet import render_lead_sheet_html
from chordlib.options import build_parser
from chordlib.outputs import build_outputs, output_name

HOST = "127.0.0.1"
DEFAULT_PORT = 8000
MAX_UPLOAD_BYTES = 100 * 1024 * 1024  # 100 MB
CHUNK = 1024 * 1024
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
# The Clement theme script (MIT, see static/clement-LICENSE.txt), served locally
# so the page needs no network access.
STATIC_FILES = {"/clement.js": ("clement.js", "text/javascript; charset=utf-8")}

# CLI options the page does not offer: the file comes from the upload, and the
# results are downloads instead of files written to a folder.
NOT_ON_PAGE = {"help", "audio", "out_dir"}
# Also left out with --public: keep_stems writes to a folder on the server and
# Demucs is too slow and heavy to run for visitors.
PUBLIC_HIDDEN = {"separate", "keep_stems"}
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
PUBLIC_TIMEOUT = 60  # seconds an idle or stalled connection may hold a thread

# The settings form, grouped: (group title, [(option dest, label)]). Every CLI
# option outside NOT_ON_PAGE must appear here (a unit test checks this).
SETTINGS = [
    ("Recognition", [
        ("engine", "Engine"),
        ("vocab", "Chord vocabulary"),
        ("level", "Chord level"),
        ("smoothing", "Smoothing"),
        ("min_dur", "Shortest chord (seconds)"),
        ("separate", "Remove vocals and drums first (Demucs)"),
        ("keep_stems", "Save the separated stems in this folder"),
    ]),
    ("Bars and rhythm", [
        ("beats_per_bar", "Beats per bar"),
        ("bars_per_line", "Bars per line"),
        ("no_bars", "No bars (skip beat tracking)"),
    ]),
    ("Key and playing", [
        ("key", "Key"),
        ("transpose", "Transpose (semitones)"),
        ("capo", "Capo fret"),
    ]),
    ("Chart and downloads", [
        ("numbers", "Nashville numbers under each bar"),
        ("compact", "Show repeated rows once (x2, x3...)"),
        ("json", "Offer a JSON download"),
        ("chordpro", "Offer a ChordPro (.cho) download"),
    ]),
]

CHOICE_LABELS = {
    ("engine", "btc"): "BTC transformer (accurate)",
    ("engine", "simple"): "Simple chroma templates (no PyTorch)",
    ("vocab", "full"): "Full: 7ths, sus, dim, aug... (170 chords)",
    ("vocab", "majmin"): "Major and minor only",
    ("level", "full"): "Full chords",
    ("level", "beginner"): "Beginner: basic triads (G7 to G)",
}

# HTML input attributes for the typed options (the parser checks them again).
INPUTS = {
    "smoothing": dict(type="number", min="0", step="0.5"),
    "min_dur": dict(type="number", min="0", step="0.1"),
    "bars_per_line": dict(type="number", min="1", max="16", step="1"),
    "transpose": dict(type="number", min="-11", max="11", step="1"),
    "capo": dict(type="number", min="0", max="11", step="1"),
    "key": dict(type="text", placeholder="guess it (or e.g. Bb, F#m)"),
    "keep_stems": dict(type="text", placeholder="folder on this computer (optional)"),
}


class OptionError(ValueError):
    """An invalid setting; the message is the parser's."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise OptionError(message)


def _actions(public=False):
    """{dest: argparse action} of the CLI options offered on the page."""
    hidden = NOT_ON_PAGE | (PUBLIC_HIDDEN if public else set())
    return {a.dest: a for a in build_parser()._actions if a.dest not in hidden}


def _flag(action):
    return isinstance(action, argparse._StoreTrueAction)


def _settings_html(engine, public=False):
    actions = _actions(public)
    esc = lambda v: html.escape(str(v), quote=True)
    out = []
    for group, fields in SETTINGS:
        out.append('<fieldset class="group"><legend>%s</legend>' % esc(group))
        for dest, label in fields:
            if dest not in actions:
                continue
            a = actions[dest]
            help_text = a.help or ""
            fid = "opt-" + dest
            default = engine if dest == "engine" else a.default
            if _flag(a):
                out.append('<label class="cl-check"><input type="checkbox" class="cl-toggle" '
                           'name="%s" id="%s"> %s</label><div class="cl-help">%s</div>'
                           % (dest, fid, esc(label), esc(help_text)))
                continue
            out.append('<div class="cl-field"><label class="cl-label" for="%s">%s</label>'
                       % (fid, esc(label)))
            if a.choices or dest == "beats_per_bar":
                if dest == "beats_per_bar":
                    choices = [(0, "Auto-detect (3/4 or 4/4)")] + [
                        (n, "%d beats" % n) for n in range(2, 13)]
                else:
                    choices = [(c, CHOICE_LABELS.get((dest, c), c)) for c in a.choices]
                out.append('<select class="cl-select" name="%s" id="%s" data-default="%s">%s</select>'
                           % (dest, fid, esc(default), "".join(
                               '<option value="%s"%s>%s</option>'
                               % (esc(v), " selected" if v == default else "", esc(t))
                               for v, t in choices)))
            else:
                value = "" if default is None else default
                out.append('<input class="cl-input" name="%s" id="%s" value="%s" data-default="%s"%s>'
                           % (dest, fid, esc(value), esc(value), "".join(
                               ' %s="%s"' % (k, esc(v)) for k, v in INPUTS[dest].items())))
            out.append('<div class="cl-help">%s</div></div>' % esc(help_text))
        out.append("</fieldset>")
    return "\n".join(out)


PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>chordchart</title>
<script src="/clement.js"></script>
<script>Clement.init({theme: "calm"});</script>
<style>
body { margin: 0; line-height: 1.5; }
header.top { position: sticky; top: 0; z-index: 2; height: 64px; box-sizing: border-box;
             display: flex; gap: 16px; align-items: center; justify-content: space-between;
             padding: 0 20px; background: var(--c-surface); border-bottom: 1px solid var(--c-border); }
.brand { font-weight: 800; font-size: 1.3em; color: var(--c-primary); }
.layout { display: grid; grid-template-columns: 21em minmax(0, 1fr); min-height: calc(100vh - 64px); }
#settings { position: sticky; top: 64px; height: calc(100vh - 64px); overflow-y: auto; box-sizing: border-box;
            padding: 20px 20px 24px; background: var(--c-surface); border-right: 1px solid var(--c-border); }
.pane-head { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; margin-bottom: 12px; }
.pane-head h2 { margin: 0; font-size: 1.2em; }
#changed { font-size: 13px; font-weight: 600; color: var(--c-muted); }
.group { border: 0; padding: 0 0 8px; margin: 0 0 16px; min-width: 0; border-bottom: 1px solid var(--c-border); }
.group:last-child { border-bottom: 0; }
.group legend { font-weight: 800; color: var(--c-primary); padding: 0; margin-bottom: 8px; }
.group .cl-field { margin-bottom: 12px; }
.group .cl-help { font-size: 12px; margin-top: 4px; }
.group .cl-check + .cl-help { margin: 0 0 10px 58px; }
#reset { width: 100%; }
#center { padding: 24px 28px 40px; min-width: 0; }
h1 { margin: 0; font-size: 1.6em; }
.card-head { display: flex; justify-content: space-between; align-items: baseline; gap: 12px;
             flex-wrap: wrap; margin-bottom: 4px; }
#took { font-size: 14px; font-weight: 600; font-variant-numeric: tabular-nums; }
.controls { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; margin-top: 16px; }
.controls input[type=file] { flex: 1 1 18em; max-width: 100%; font: 15px var(--c-font); color: var(--c-ink); }
#status { margin: 16px 0 0; display: none; }
.status-line { display: flex; justify-content: space-between; gap: 12px; margin-bottom: 8px; font-size: 14px; }
#elapsed { font-variant-numeric: tabular-nums; }
/* Indeterminate bar: the server reports no percentage, so a segment slides along the track. */
.progress { position: relative; height: 10px; border-radius: 999px; background: var(--c-soft); overflow: hidden; }
.progress span { position: absolute; top: 0; bottom: 0; left: 0; width: 35%; border-radius: inherit;
                 background: var(--c-primary); animation: progress-slide 1.6s var(--c-ease, ease-in-out) infinite; }
@keyframes progress-slide { from { transform: translateX(-100%); } to { transform: translateX(286%); } }
@media (prefers-reduced-motion: reduce) {
  .progress span { animation: none; width: 100%; opacity: 0.5; }
}
#error { margin: 16px 0 0; white-space: pre-wrap; display: none; }
#empty { margin-top: 20px; padding: 48px 20px; text-align: center; color: var(--c-muted);
         border: 2px dashed var(--c-border); border-radius: var(--c-radius-box); }
#result { display: none; margin-top: 20px; }
#downloads { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
#downloads a { text-decoration: none; }
#notes { margin-top: 12px; display: none; white-space: pre-wrap; }
#sheet { display: block; width: 100%; height: calc(100vh - 150px); min-height: 28em; margin-top: 16px;
         border: 1px solid var(--c-border); border-radius: var(--c-radius-box); background: var(--c-bg); }
@media (max-width: 860px) {
  .layout { grid-template-columns: 1fr; }
  #settings { position: static; height: auto; border-right: 0; border-bottom: 1px solid var(--c-border); }
  #center { order: -1; padding: 20px; }
}
</style>
</head>
<body>
<header class="top">
<div class="brand">chordchart</div>
<div id="picker"></div>
</header>
<div class="layout">
<aside id="settings" aria-label="Settings">
<div class="pane-head"><h2>Settings</h2><span id="changed"></span></div>
<form id="options" onsubmit="return false">
__SETTINGS__
</form>
<button id="reset" class="cl-btn cl-btn--ghost" type="button">Reset to defaults</button>
</aside>
<main id="center">
<section class="cl-card">
<div class="card-head"><h1>Make a lead sheet</h1><span id="took" class="cl-muted" role="status"></span></div>
<p class="cl-muted">Pick an audio file (mp3, wav, m4a, webm, opus, flac... up to __MAX_MB__ MB). __WHERE__
The settings on the left apply to the next chart.</p>
<div class="controls">
<input type="file" id="file" aria-label="Audio file" accept="audio/*,video/webm,.m4a,.opus,.flac">
<button id="go" class="cl-btn" type="button">Make chart</button>
</div>
<div id="status">
<div class="status-line" role="status"><span id="statusText" class="cl-muted"></span><span id="elapsed" class="cl-muted"></span></div>
<div id="progress" class="progress" role="progressbar" aria-label="Preparing the lead sheet"><span></span></div>
</div>
<div id="error" class="cl-alert cl-alert--warn" role="alert"></div>
</section>
<div id="empty">Your chords will appear here.</div>
<section id="result">
<div id="downloads"></div>
<div id="notes" class="cl-alert"></div>
<iframe id="sheet" title="Lead sheet" sandbox=""></iframe>
</section>
</main>
</div>
<script>
const MAX_BYTES = __MAX_BYTES__;
const STORE = "chordchart-settings";
const fileInput = document.getElementById("file");
const button = document.getElementById("go");
const form = document.getElementById("options");
const changedBox = document.getElementById("changed");
const statusBox = document.getElementById("status");
const statusText = document.getElementById("statusText");
const elapsedText = document.getElementById("elapsed");
let elapsedTimer = null;
const tookText = document.getElementById("took");
const errorBox = document.getElementById("error");
const resultBox = document.getElementById("result");
const downloads = document.getElementById("downloads");
const notesBox = document.getElementById("notes");
const sheet = document.getElementById("sheet");
let sheetHtml = "";
let fileUrls = [];

Clement.picker(document.getElementById("picker"));

// The lead sheet is a sandboxed, script-free page: give it the active theme's
// colours as CSS variables so it follows the picker.
function themedSheet(html) {
  const cur = Clement.current();
  const vars = Clement.tokens(cur.theme, cur.resolved);
  const css = ":root{" + Object.keys(vars).map(k => k + ":" + vars[k]).join(";") +
              ";color-scheme:" + cur.resolved + "}";
  return html.replace("</head>", "<style>" + css + "</style></head>");
}
Clement.on("change", () => { if (sheetHtml) sheet.srcdoc = themedSheet(sheetHtml); });

// Settings: only values that differ from the default are sent (and remembered).
function changedSettings() {
  const out = {};
  for (const el of form.elements) {
    if (!el.name) continue;
    if (el.type === "checkbox") { if (el.checked) out[el.name] = "1"; }
    else if (el.value.trim() !== el.dataset.default) out[el.name] = el.value.trim();
  }
  return out;
}
function showChanged() {
  const values = changedSettings();
  const n = Object.keys(values).length;
  changedBox.textContent = n ? n + (n === 1 ? " setting changed" : " settings changed") : "defaults";
  try { localStorage.setItem(STORE, JSON.stringify(values)); } catch (e) {}
}
function applySettings(values) {
  for (const el of form.elements) {
    if (!el.name) continue;
    if (el.type === "checkbox") el.checked = values[el.name] === "1";
    else el.value = el.name in values ? values[el.name] : el.dataset.default;
  }
  showChanged();
}
try { applySettings(JSON.parse(localStorage.getItem(STORE) || "{}")); } catch (e) { showChanged(); }
form.addEventListener("input", showChanged);
form.addEventListener("change", showChanged);
document.getElementById("reset").addEventListener("click", () => applySettings({}));

function showStatus(text) {
  statusText.textContent = text;
  statusBox.style.display = text ? "block" : "none";
  clearInterval(elapsedTimer);
  elapsedText.textContent = "";
  if (!text) return;
  const started = Date.now();
  const tick = () => {
    const secs = Math.floor((Date.now() - started) / 1000);
    elapsedText.textContent = Math.floor(secs / 60) + ":" + String(secs % 60).padStart(2, "0");
  };
  tick();
  elapsedTimer = setInterval(tick, 1000);
}
function showError(text) {
  errorBox.textContent = text;
  errorBox.style.display = text ? "block" : "none";
  showStatus("");
}
function showDownloads(files) {
  fileUrls.forEach(u => URL.revokeObjectURL(u));
  fileUrls = [];
  downloads.replaceChildren();
  const label = document.createElement("span");
  label.className = "cl-muted";
  label.textContent = "Download:";
  downloads.append(label);
  for (const f of files) {
    const url = URL.createObjectURL(new Blob([f.text], {type: "text/plain;charset=utf-8"}));
    fileUrls.push(url);
    const a = document.createElement("a");
    a.className = "cl-chip";
    a.href = url;
    a.download = f.name;
    a.textContent = f.name;
    downloads.append(a);
  }
}

button.addEventListener("click", async () => {
  showError("");
  const file = fileInput.files[0];
  if (!file) { showError("Choose an audio file first."); return; }
  if (file.size > MAX_BYTES) { showError("That file is over __MAX_MB__ MB, which is too large."); return; }
  const params = new URLSearchParams(changedSettings());
  params.set("format", "bundle");
  button.disabled = true;
  resultBox.style.display = "none";
  tookText.textContent = "";
  const startedAt = performance.now();
  showStatus("Preparing the lead sheet for " + file.name + "... " +
             (params.has("separate") ? "Removing vocals and drums can take several minutes."
                                     : "This can take a minute."));
  try {
    const response = await fetch("/chart?" + params.toString(), {
      method: "POST",
      headers: {"Content-Type": "application/octet-stream",
                "X-File-Name": encodeURIComponent(file.name)},
      body: file,
    });
    const text = await response.text();
    if (!response.ok) { showError(text || ("Error " + response.status)); return; }
    const data = JSON.parse(text);
    sheetHtml = data.sheet;
    sheet.srcdoc = themedSheet(sheetHtml);
    showDownloads(data.files);
    notesBox.textContent = data.notes.join("\\n");
    notesBox.style.display = data.notes.length ? "block" : "none";
    resultBox.style.display = "block";
    document.getElementById("empty").style.display = "none";
    showStatus("");
    const seconds = (performance.now() - startedAt) / 1000;
    tookText.textContent = "Made in " + seconds.toFixed(1) + " s";
    tookText.title = file.name + " took " + seconds.toFixed(1) + " seconds, from upload to lead sheet";
  } catch (err) {
    showError("Could not reach the chordchart server: " + err);
  } finally {
    button.disabled = false;
  }
});
</script>
</body>
</html>
"""


WHERE_LOCAL = "It is analysed on this computer and deleted afterwards."
WHERE_PUBLIC = ("It is uploaded to this server, analysed, and deleted right after; "
                "nothing is kept.")


def _mb(n_bytes):
    return "%g" % round(n_bytes / (1024 * 1024), 1)


def render_page(engine="btc", public=False, max_bytes=MAX_UPLOAD_BYTES):
    """The upload page, with the settings form (this engine preselected)."""
    return (PAGE_TEMPLATE.replace("__MAX_BYTES__", str(max_bytes))
            .replace("__MAX_MB__", _mb(max_bytes))
            .replace("__WHERE__", WHERE_PUBLIC if public else WHERE_LOCAL)
            .replace("__SETTINGS__", _settings_html(engine, public)))


PAGE = render_page()


def default_analysis_args(engine="btc"):
    """The CLI defaults with this engine (no audio files, no --out-dir)."""
    return parse_settings("", engine)


def parse_settings(query, engine="btc", public=False):
    """CLI options from the query string of POST /chart.

    Each parameter is an option name without the leading dashes (bars_per_line=2
    or bars-per-line=2); on/off options take 1/true/on or 0/false/off; empty
    values mean the default; format is ignored. engine is the default engine.
    With public=True the PUBLIC_HIDDEN settings are unknown names.
    Raises OptionError for unknown names and invalid values (the parser's message).
    """
    actions = _actions(public)
    argv = []
    seen = set()
    for name, value in urllib.parse.parse_qsl(query, keep_blank_values=True):
        if name == "format":
            continue
        dest = name.replace("-", "_")
        if dest not in actions:
            raise OptionError("unknown setting: %s" % name)
        if dest in seen:
            raise OptionError("setting given twice: %s" % name)
        seen.add(dest)
        option = actions[dest].option_strings[-1]
        value = value.strip()
        if _flag(actions[dest]):
            if value.lower() in ("1", "true", "on", "yes"):
                argv.append(option)
            elif value.lower() not in ("", "0", "false", "off", "no"):
                raise OptionError("%s: use 1 or 0, got %r" % (option, value))
        elif value:
            argv.extend([option, value])
    if "--engine" not in argv:
        argv[:0] = ["--engine", engine]
    args = build_parser(_Parser, prog="settings").parse_args(argv + ["upload"])
    del args.audio
    args.out_dir = None
    return args


def upload_name(header_value):
    """Base name of the uploaded file from the URL-encoded X-File-Name header."""
    name = urllib.parse.unquote(header_value or "")
    name = name.replace("\\", "/").rsplit("/", 1)[-1].strip()
    return name or "upload"


def safe_suffix(name):
    """The file's extension when it is plain (e.g. '.m4a'), else ''."""
    ext = os.path.splitext(name)[1]
    return ext if re.fullmatch(r"\.[A-Za-z0-9]{1,10}", ext) else ""


def bundle_json(result, args, sheet):
    """JSON of the lead sheet, every output file and the analysis notes."""
    files = [{"name": output_name(result.title, ".leadsheet.html"), "text": sheet}]
    files += [{"name": output_name(result.title, suffix), "text": text}
              for suffix, text in build_outputs(result, args).items()]
    return json.dumps({"sheet": sheet, "files": files, "notes": list(result.notes)},
                      ensure_ascii=False)


class ChartHandler(BaseHTTPRequestHandler):
    """GET / serves the page; POST /chart turns the request body into a lead sheet."""

    server_version = "chordchart"
    protocol_version = "HTTP/1.1"

    def setup(self):
        # With --public a stalled or idle connection gives up its thread.
        self.timeout = getattr(self.server, "request_timeout", None)
        super().setup()

    def _engine(self):
        args = getattr(self.server, "analysis_args", None)
        return getattr(args, "engine", None) or "btc"

    def _public(self):
        return bool(getattr(self.server, "public", False))

    def _max_bytes(self):
        return getattr(self.server, "max_upload_bytes", MAX_UPLOAD_BYTES)

    def _discard_body(self):
        """Read and drop an upload we are refusing, so the client gets our answer
        instead of a connection reset (only when it is within the size limit)."""
        try:
            remaining = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return
        if not 0 < remaining <= self._max_bytes():
            return
        while remaining > 0:
            chunk = self.rfile.read(min(CHUNK, remaining))
            if not chunk:
                break
            remaining -= len(chunk)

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
        path = urllib.parse.urlsplit(self.path).path
        if path in ("/", "/index.html"):
            self._send(HTTPStatus.OK,
                       render_page(self._engine(), self._public(), self._max_bytes()),
                       "text/html; charset=utf-8")
        elif path in STATIC_FILES:
            file_name, content_type = STATIC_FILES[path]
            with open(os.path.join(STATIC_DIR, file_name), encoding="utf-8") as f:
                self._send(HTTPStatus.OK, f.read(), content_type)
        else:
            self._send(HTTPStatus.NOT_FOUND, "Not found.")

    def do_POST(self):
        url = urllib.parse.urlsplit(self.path)
        if url.path != "/chart":
            self._send(HTTPStatus.NOT_FOUND, "Not found.", close=True)
            return
        try:
            args = parse_settings(url.query, self._engine(), self._public())
        except OptionError as exc:
            self._discard_body()
            self._send(HTTPStatus.BAD_REQUEST, "Invalid setting: %s" % exc, close=True)
            return
        bundle = ("format", "bundle") in urllib.parse.parse_qsl(url.query)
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
        if length > self._max_bytes():
            self._send(HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                       "That file is over %s MB, which is too large." % _mb(self._max_bytes()),
                       close=True)
            return
        if length == 0:
            self._send(HTTPStatus.BAD_REQUEST, "No file was sent.", close=True)
            return

        jobs = getattr(self.server, "jobs", None)
        if jobs is not None and not jobs.acquire(blocking=False):
            self._discard_body()
            data = "The server is busy with other charts. Please try again in a minute."
            self.send_response(HTTPStatus.SERVICE_UNAVAILABLE)
            self.send_header("Retry-After", "30")
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(data.encode("utf-8"))))
            self.send_header("Connection", "close")
            self.close_connection = True
            self.end_headers()
            self.wfile.write(data.encode("utf-8"))
            return
        try:
            self._analyse_upload(length, args, bundle)
        finally:
            if jobs is not None:
                jobs.release()

    def _analyse_upload(self, length, args, bundle):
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
                result = analyze(tmp_path, args)
                result.title = name
                page = render_lead_sheet_html(result, args)
                if bundle:
                    body = bundle_json(result, args, page)
                    content_type = "application/json; charset=utf-8"
                else:
                    body, content_type = page, "text/html; charset=utf-8"
            except (Exception, SystemExit) as exc:
                # shown on the page instead of stopping the server; SystemExit
                # comes from the CLI-style Demucs checks (e.g. Demucs not installed)
                traceback.print_exc(file=sys.stderr)
                self._send(HTTPStatus.INTERNAL_SERVER_ERROR,
                           "Could not analyse %s: %s" % (name, str(exc) or type(exc).__name__))
                return
            self._send(HTTPStatus.OK, body, content_type)
        finally:
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def make_server(port=DEFAULT_PORT, engine="btc", host=HOST, public=False,
                max_bytes=MAX_UPLOAD_BYTES, max_jobs=1):
    """The chordchart HTTP server. Any host but a loopback one needs public=True;
    public adds the PUBLIC_HIDDEN, max_jobs and timeout limits (see the module doc)."""
    if host not in LOOPBACK and not public:
        raise ValueError("listening on %s makes the page reachable from other computers; "
                         "add --public to do that safely" % host)
    # One thread per connection: browsers keep connections open (HTTP/1.1
    # keep-alive), which would block every other tab or client on a
    # single-threaded server. Each upload is analysed on its own thread.
    server = ThreadingHTTPServer((host, port), ChartHandler)
    server.daemon_threads = True
    server.analysis_args = default_analysis_args(engine)
    server.public = public
    server.max_upload_bytes = max_bytes
    server.jobs = threading.BoundedSemaphore(max_jobs) if public else None
    server.request_timeout = PUBLIC_TIMEOUT if public else None
    return server


def _default_port():
    """$PORT when set (hosting services set it), else 8000."""
    try:
        return int(os.environ.get("PORT", ""))
    except ValueError:
        return DEFAULT_PORT


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m chordlib.web",
                                description="Local web page: audio file -> lead sheet.")
    p.add_argument("--host", default=HOST,
                   help="address to listen on (default 127.0.0.1); anything else needs --public, "
                        "e.g. --host 0.0.0.0 on a hosting service")
    p.add_argument("--port", type=int, default=_default_port(),
                   help="port (default $PORT if set, else 8000)")
    p.add_argument("--engine", choices=["btc", "simple"], default="btc",
                   help="engine preselected on the page: btc = transformer model (default); "
                        "simple = chroma templates, no PyTorch")
    p.add_argument("--public", action="store_true",
                   help="for hosting on the internet: no Demucs or keep-stems settings, "
                        "--max-jobs analyses at once, idle connections time out")
    p.add_argument("--max-mb", type=float, default=100,
                   help="largest upload in MB (default 100)")
    p.add_argument("--max-jobs", type=int, default=1,
                   help="with --public: analyses run at once; more get 'busy' (default 1)")
    args = p.parse_args(argv)
    if args.max_mb <= 0 or args.max_jobs < 1:
        p.error("--max-mb must be above 0 and --max-jobs at least 1")
    try:
        server = make_server(args.port, args.engine, args.host, args.public,
                             int(args.max_mb * 1024 * 1024), args.max_jobs)
    except ValueError as exc:
        p.error(str(exc))
    shown = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    print("chordchart is running at http://%s:%d/%s  (Ctrl+C to stop)"
          % (shown, server.server_port, "  [public mode]" if args.public else ""))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
