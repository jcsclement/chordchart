"""Command-line options of chordchart, shared by the CLI and the web page.

build_parser() returns the argparse parser of chordchart.py; the web page
(chordlib.web) parses its settings with the same parser, so both accept the
same options with the same checks and defaults.
"""
import argparse
import math

from chordlib import chart


def _parse_int(text):
    try:
        return int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("invalid integer value: %r" % text)


def _parse_float(text):
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("invalid number: %r" % text)
    if not math.isfinite(value):
        raise argparse.ArgumentTypeError("must be a finite number, got %r" % text)
    return value


def capo_fret(text):
    value = _parse_int(text)
    if not 0 <= value <= 11:
        raise argparse.ArgumentTypeError("must be between 0 and 11, got %d" % value)
    return value


def non_negative_float(text):
    value = _parse_float(text)
    if value < 0:
        raise argparse.ArgumentTypeError("must be at least 0, got %s" % text)
    return value


def positive_int(text):
    value = _parse_int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1, got %d" % value)
    return value


def beats_per_bar(text):
    value = _parse_int(text)
    if value != 0 and not 2 <= value <= 12:
        raise argparse.ArgumentTypeError(
            "must be 0 (auto-detect) or between 2 and 12, got %d" % value)
    return value


def key_name(text):
    try:
        chart.parse_key(text)
    except ValueError:
        raise argparse.ArgumentTypeError(
            "invalid key %r: use A-G with optional # or b, plus m for minor "
            "(e.g. C, Bb, F#m)" % text)
    return text


def semitone_shift(text):
    value = _parse_int(text)
    if not -11 <= value <= 11:
        raise argparse.ArgumentTypeError("must be between -11 and 11, got %d" % value)
    return value


def build_parser(parser_class=argparse.ArgumentParser, prog=None):
    """The chordchart.py argument parser (audio files plus every option)."""
    p = parser_class(prog=prog, description="Audio file -> chord chart (BTC chord recognition).")
    p.add_argument("audio", nargs="+", help="audio file(s): mp3, wav, m4a, webm, opus, flac...")
    p.add_argument("--engine", choices=["btc", "simple"], default="btc",
                   help="btc = transformer model (default, accurate); simple = chroma templates, no PyTorch")
    p.add_argument("--vocab", choices=["full", "majmin"], default="full",
                   help="full = 7ths, sus, dim, aug... (170 chords); majmin = major/minor only")
    p.add_argument("--level", choices=["full", "beginner"], default="full",
                   help="beginner = show every chord as a basic triad (G7 -> G, Am7 -> Am)")
    p.add_argument("--separate", action="store_true",
                   help="remove vocals and drums with Demucs first (needs requirements-separation.txt)")
    p.add_argument("--keep-stems", metavar="DIR", help="with --separate: save the Demucs stems in DIR")
    p.add_argument("--capo", type=capo_fret, default=0,
                   help="show chord shapes for a capo on this fret (0-11)")
    p.add_argument("--transpose", type=semitone_shift, default=0,
                   help="shift the key and chord names by this many semitones (-11 to 11) "
                        "in the .txt chart and .csv; combinable with --capo; .lab is unchanged")
    p.add_argument("--key", type=key_name,
                   help="use this key instead of the guess, e.g. Bb or F#m "
                        "(also sets sharp or flat spelling)")
    p.add_argument("--min-dur", type=non_negative_float, default=0.6,
                   help="chords shorter than this many seconds are merged away (default 0.6)")
    p.add_argument("--smoothing", type=non_negative_float, default=6.0,
                   help="higher = fewer, steadier chord changes (default 6)")
    p.add_argument("--beats-per-bar", type=beats_per_bar, default=0,
                   help="2-12, e.g. 3 or 4; default 0 = auto-detect 3/4 vs 4/4")
    p.add_argument("--bars-per-line", type=positive_int, default=4,
                   help="bars on each line of the bar view (default 4)")
    p.add_argument("--no-bars", action="store_true", help="skip beat tracking and the bar view")
    p.add_argument("--numbers", action="store_true",
                   help="also show the bars as Nashville numbers (1, 4, 5, 6m, b7...) "
                        "relative to the key, below the bar view")
    p.add_argument("--compact", action="store_true",
                   help="collapse consecutive identical bar-view lines into one line "
                        "marked x2, x3...")
    p.add_argument("--json", action="store_true",
                   help="also write <song>.chords.json with the analysis (key, tempo, "
                        "bar times, simplified and raw segments; untransposed labels)")
    p.add_argument("--chordpro", action="store_true",
                   help="also write <song>.cho in ChordPro format (title, key, tempo and "
                        "capo directives, one line of [chords] per bar-view row)")
    p.add_argument("--out-dir", help="where to write results (default: next to the audio file)")
    return p
