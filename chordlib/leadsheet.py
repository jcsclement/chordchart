"""Render an AnalysisResult as a self-contained HTML lead sheet.

render_lead_sheet_html(result) returns one HTML page with inline CSS only:
no scripts, external files or network requests. Every text value taken from
the result is HTML-escaped. Colours and font are Clement theme variables
(--c-*) with plain fallbacks: the web page themes the sheet by defining them,
and the file still reads on its own.
"""
import html
import os

from chordlib import chart
from chordlib.outputs import chart_view

BARS_PER_ROW = 4  # default; options.bars_per_line changes it

_CSS = """
body { font-family: var(--c-font, Georgia, "Times New Roman", serif); color: var(--c-ink, #111);
       background: var(--c-bg, #fff); margin: 2em auto; max-width: 52em; padding: 0 1em; }
h1 { text-align: center; margin: 0 0 0.3em; font-size: 2em; }
.meta { text-align: center; margin: 0 0 0.6em; color: var(--c-muted, #111); }
.meta span { margin: 0 0.9em; white-space: nowrap; }
.meta b { color: var(--c-ink, #111); }
.used { text-align: center; margin: 0 0 1.6em; color: var(--c-muted, #111); }
.used b { display: inline-block; margin: 0.15em 0.2em; padding: 0.05em 0.6em; color: var(--c-primary, #111);
          background: var(--c-soft, transparent); border-radius: 999px; }
.sheet { background: var(--c-surface, #fff); border: 1px solid var(--c-border, transparent);
         border-radius: var(--c-radius-box, 0); padding: 1em 1em 0.2em; }
.row { display: flex; margin: 0 0 1em; }
.bar { flex: 0 0 25%; min-width: 0; box-sizing: border-box; min-height: 4.2em; padding: 0.2em 0.5em 0.4em;
       border-left: 1px solid var(--c-ink, #111); position: relative; }
.bar:last-child { border-right: 1px solid var(--c-ink, #111); }
.bar.final { border-right: 6px double var(--c-ink, #111); }
.num { font-size: 0.7em; color: var(--c-muted, #777); }
.chords { font-weight: bold; font-size: 1.25em; margin: 0.1em 0 0.2em; color: var(--c-primary, #111); }
.chords b + b { margin-left: 0.8em; }
.nashville { font-size: 0.85em; color: var(--c-accent, #555); font-weight: bold; }
.row { align-items: stretch; }
.repeat { align-self: center; margin-left: 0.6em; font-weight: bold; color: var(--c-accent, #111); }
.slashes { color: var(--c-muted, #aaa); opacity: 0.7; letter-spacing: 0.6em; font-family: "Courier New", monospace; }
.note { margin-top: 2em; font-size: 0.85em; color: var(--c-muted, #555); font-style: italic; text-align: center; }
@media print { body { background: #fff; color: #111; } .sheet { border: 0; padding: 0; } }
"""


def _esc(value):
    return html.escape(str(value), quote=True)


def _bar_cells(segs, bars, name):
    """[(bar number, [chord labels])] for the bar grid.

    With bar times, each bar holds one or two chords (see chart.bar_contents).
    Without them, each simplified segment becomes one box.
    """
    bars = list(bars or [])
    if len(bars) >= 2:
        return [(i + 1, chart.bar_contents(segs, bars[i], bars[i + 1]))
                for i in range(len(bars) - 1)]
    return [(i + 1, [lab]) for i, (_, _, lab) in enumerate(segs)]


def _chords_used(segs, name):
    """Chord names, most-played first (no-chord and unknown left out)."""
    time_on = {}
    for s, e, lab in segs:
        n = name(lab)
        if n not in ("N.C.", "?"):
            time_on[n] = time_on.get(n, 0.0) + (e - s)
    return sorted(time_on, key=lambda n: -time_on[n])


def _rows(cells, per_row, compact):
    """[[cells of one row], repeat count]; compact merges identical consecutive rows."""
    rows = []
    for start in range(0, len(cells), per_row):
        row = cells[start:start + per_row]
        same = rows and [c for _, c in rows[-1][0]] == [c for _, c in row]
        if compact and same:
            rows[-1][1] += 1
        else:
            rows.append([row, 1])
    return rows


def render_lead_sheet_html(result, options=None):
    """Return a self-contained HTML page showing a bar-grid lead sheet of result.

    options is an argparse-style namespace (missing attributes use the CLI
    defaults): transpose, capo, level ('beginner' shows basic triads),
    bars_per_line, numbers (Nashville numbers under each bar) and compact
    (identical consecutive rows shown once, marked x2, x3...).
    """
    opt = lambda name, default: getattr(options, name, default) if options is not None else default
    capo = opt("capo", 0) or 0
    shift = opt("transpose", 0) or 0
    beginner = opt("level", "full") == "beginner"
    per_row = max(1, int(opt("bars_per_line", BARS_PER_ROW) or BARS_PER_ROW))
    numbers = bool(opt("numbers", False))
    compact = bool(opt("compact", False))

    segs, info = chart_view(result, options)
    if "key_flats" not in info and not shift:
        info["key_flats"] = result.key_flats  # a chosen spelling, even without key_set
    if info["key"]:
        shape_key, flats, key_flats = chart._spelling(info, -capo)
        key_text = chart.display(info["key"], 0, key_flats)
    else:
        shape_key, flats, key_text = None, False, "unknown"
    name = lambda lab: chart.display(lab, -capo, flats, beginner)

    title = os.path.splitext(result.title)[0] or result.title
    bpb = int(result.beats_per_bar or 4)
    tempo = "~%d BPM" % round(result.tempo) if result.tempo else "unknown"

    meta = [("Key", key_text), ("Tempo", tempo), ("Time", "%d/4" % bpb),
            ("Length", chart.fmt_time(result.length))]
    if shift:
        meta.append(("Transposed", "%+d semitones" % shift))
    if capo:
        meta.append(("Capo", "%d (shapes in %s)" % (capo, chart.display(shape_key, 0, flats))
                     if shape_key else "%d" % capo))
    used = _chords_used(segs, name)
    cells = _bar_cells(segs, result.bars, name)
    slashes = " ".join("/" * bpb)
    css = _CSS + ".bar { flex-basis: %.4f%%; }\n" % (100.0 / per_row)

    L = ["<!DOCTYPE html>", '<html lang="en">', "<head>", '<meta charset="utf-8">',
         "<title>%s - lead sheet</title>" % _esc(title), "<style>%s</style>" % css,
         "</head>", "<body>", "<h1>%s</h1>" % _esc(title)]
    L.append('<p class="meta">%s</p>' % "".join(
        "<span>%s: <b>%s</b></span>" % (_esc(k), _esc(v)) for k, v in meta))
    L.append('<p class="used">Chords used: %s</p>' % (
        "".join("<b>%s</b>" % _esc(n) for n in used) or "none"))
    if numbers and info["key"]:
        L.append('<p class="used">Numbers: 1 = %s</p>' % _esc(key_text))
    L.append('<div class="sheet">')
    rows = _rows(cells, per_row, compact)
    for r, (row, count) in enumerate(rows):
        L.append('<div class="row">')
        for j, (num, chords) in enumerate(row):
            last = r == len(rows) - 1 and j == len(row) - 1
            cell = ('<div class="%s"><div class="num">%d</div>'
                    '<div class="chords">%s</div><div class="slashes">%s</div>'
                    % ("bar final" if last else "bar", num,
                       "".join("<b>%s</b>" % _esc(name(c)) for c in chords), slashes))
            if numbers and info["key"]:
                cell += '<div class="nashville">%s</div>' % _esc(
                    " ".join(chart.nashville(c, info["key"], beginner) for c in chords))
            L.append(cell + "</div>")
        if count > 1:
            L.append('<div class="repeat">x%d</div>' % count)
        L.append("</div>")
    L.append("</div>")
    for note in result.notes:
        L.append('<p class="note">%s</p>' % _esc(note))
    L.append('<p class="note">Auto-transcribed by chordchart (%s): always check by ear '
             "before teaching from it.</p>" % _esc(result.engine))
    L.extend(["</body>", "</html>"])
    return "\n".join(L) + "\n"
