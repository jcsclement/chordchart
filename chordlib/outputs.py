"""Turn an AnalysisResult into chordchart's output files, as text.

chart_view() applies the display options (--transpose, --capo, --key spelling)
the way the text chart shows them; build_outputs() returns every file the CLI
writes for one song, so the CLI and the web page produce the same files.
"""
import csv
import io
import os

from chordlib import chart
from chordlib.analysis import result_to_json


def _opt(args, name, default):
    value = getattr(args, name, default)
    return default if value is None else value


def chart_view(result, args):
    """(segments, info) for rendering: segments shifted by --transpose and the
    info dict chart.render() and chart.render_chordpro() expect."""
    segs = result.segments
    shift = _opt(args, "transpose", 0)
    key = result.key
    if shift:
        segs = chart.transpose_segments(segs, shift)
        key = chart.transpose_label(key, shift)
    info = dict(title=result.title, engine=result.engine, length=result.length,
                tempo=result.tempo, beats_per_bar=result.beats_per_bar,
                meter_src=result.meter_src, key=key,
                capo=_opt(args, "capo", 0), min_dur=_opt(args, "min_dur", 0.6))
    if shift:
        info["transposed"] = shift
    if result.key_set:
        # the --key spelling applies to the key as given; a shifted key uses the usual one
        info.update(key_set=True, key_flats=None if shift else result.key_flats)
    return segs, info


def build_outputs(result, args):
    """{suffix: text} of every output file for result, in the order the CLI
    writes them: .chords.txt, .lab, .chords.csv, then .chords.json with --json
    and .cho with --chordpro. The CSV text uses \\r\\n line ends (csv module);
    the others use \\n."""
    segs, info = chart_view(result, args)
    capo = _opt(args, "capo", 0)
    beginner = _opt(args, "level", "full") == "beginner"
    bars_per_line = _opt(args, "bars_per_line", 4)
    out = {}
    out[".chords.txt"] = chart.render(
        segs, result.raw_segments, result.bars, info, transpose=-capo,
        bars_per_line=bars_per_line, beginner=beginner,
        numbers=_opt(args, "numbers", False), compact=_opt(args, "compact", False))
    out[".lab"] = "".join("%.3f %.3f %s\n" % (s, e, lab) for s, e, lab in result.raw_segments)
    buf = io.StringIO(newline="")
    w = csv.writer(buf)
    w.writerow(["start_sec", "end_sec", "chord", "chord_as_played"])
    for s, e, lab in segs:
        w.writerow(["%.2f" % s, "%.2f" % e, chart.display(lab),
                    chart.display(lab, -capo, beginner=beginner)])
    out[".chords.csv"] = buf.getvalue()
    if _opt(args, "json", False):
        out[".chords.json"] = result_to_json(result)
    if _opt(args, "chordpro", False):
        out[".cho"] = chart.render_chordpro(segs, result.bars, info, transpose=-capo,
                                            bars_per_line=bars_per_line, beginner=beginner)
    return out


def output_name(title, suffix):
    """File name of one output, e.g. ('My Song.mp3', '.cho') -> 'My Song.cho'."""
    return (os.path.splitext(title)[0] or title) + suffix
