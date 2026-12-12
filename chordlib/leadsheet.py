"""Render an AnalysisResult as a self-contained HTML lead sheet.

render_lead_sheet_html(result) returns one HTML page with inline CSS only:
no scripts, external files or network requests. Every text value taken from
the result is HTML-escaped.
"""
import html
import os

from chordlib import chart

BARS_PER_ROW = 4

_CSS = """
body { font-family: Georgia, "Times New Roman", serif; color: #111; background: #fff;
       margin: 2em auto; max-width: 52em; padding: 0 1em; }
h1 { text-align: center; margin: 0 0 0.3em; font-size: 2em; }
.meta { text-align: center; margin: 0 0 0.6em; }
.meta span { margin: 0 0.9em; white-space: nowrap; }
.used { text-align: center; margin: 0 0 1.6em; }
.used b { margin: 0 0.35em; }
.row { display: flex; margin: 0 0 1em; }
.bar { flex: 0 0 25%; box-sizing: border-box; min-height: 4.2em; padding: 0.2em 0.5em 0.4em;
       border-left: 1px solid #111; position: relative; }
.bar:last-child { border-right: 1px solid #111; }
.bar.final { border-right: 6px double #111; }
.num { font-size: 0.7em; color: #777; }
.chords { font-weight: bold; font-size: 1.25em; margin: 0.1em 0 0.2em; }
.chords b + b { margin-left: 0.8em; }
.slashes { color: #aaa; letter-spacing: 0.6em; font-family: "Courier New", monospace; }
.note { margin-top: 2em; font-size: 0.85em; color: #555; font-style: italic; text-align: center; }
"""


def _esc(value):
    return html.escape(str(value), quote=True)


def _bar_cells(result, name):
    """[(bar number, [chord names])] for the bar grid.

    With bar times, each bar holds one or two chords (see chart.bar_contents).
    Without them, each simplified segment becomes one box.
    """
    bars = list(result.bars or [])
    if len(bars) >= 2:
        return [(i + 1, [name(c) for c in chart.bar_contents(result.segments, bars[i], bars[i + 1])])
                for i in range(len(bars) - 1)]
    return [(i + 1, [name(lab)]) for i, (_, _, lab) in enumerate(result.segments)]


def _chords_used(result, name):
    """Chord names, most-played first (no-chord and unknown left out)."""
    time_on = {}
    for s, e, lab in result.segments:
        n = name(lab)
        if n not in ("N.C.", "?"):
            time_on[n] = time_on.get(n, 0.0) + (e - s)
    return sorted(time_on, key=lambda n: -time_on[n])


def render_lead_sheet_html(result):
    """Return a self-contained HTML page showing a bar-grid lead sheet of result."""
    if result.key:
        key_flats = result.key_flats
        if key_flats is None:
            key_flats = result.key in chart.FLAT_KEYS
        key_text = chart.display(result.key, 0, key_flats)
    else:
        key_flats, key_text = False, "unknown"
    name = lambda lab: chart.display(lab, 0, key_flats)

    title = os.path.splitext(result.title)[0] or result.title
    bpb = int(result.beats_per_bar or 4)
    tempo = "~%d BPM" % round(result.tempo) if result.tempo else "unknown"

    meta = [("Key", key_text), ("Tempo", tempo), ("Time", "%d/4" % bpb),
            ("Length", chart.fmt_time(result.length))]
    used = _chords_used(result, name)
    cells = _bar_cells(result, name)
    slashes = " ".join("/" * bpb)

    L = ["<!DOCTYPE html>", '<html lang="en">', "<head>", '<meta charset="utf-8">',
         "<title>%s - lead sheet</title>" % _esc(title), "<style>%s</style>" % _CSS,
         "</head>", "<body>", "<h1>%s</h1>" % _esc(title)]
    L.append('<p class="meta">%s</p>' % "".join(
        "<span>%s: <b>%s</b></span>" % (_esc(k), _esc(v)) for k, v in meta))
    L.append('<p class="used">Chords used: %s</p>' % (
        "".join("<b>%s</b>" % _esc(n) for n in used) or "none"))
    L.append('<div class="sheet">')
    for start in range(0, len(cells), BARS_PER_ROW):
        L.append('<div class="row">')
        for num, chords in cells[start:start + BARS_PER_ROW]:
            cls = "bar final" if num == len(cells) else "bar"
            L.append('<div class="%s"><div class="num">%d</div>'
                     '<div class="chords">%s</div><div class="slashes">%s</div></div>'
                     % (cls, num, "".join("<b>%s</b>" % _esc(c) for c in chords), slashes))
        L.append("</div>")
    L.append("</div>")
    L.append('<p class="note">Auto-transcribed by chordchart (%s): always check by ear '
             "before teaching from it.</p>" % _esc(result.engine))
    L.extend(["</body>", "</html>"])
    return "\n".join(L) + "\n"
