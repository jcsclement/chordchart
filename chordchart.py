#!/usr/bin/env python3
"""chordchart: turn an audio file into a readable chord chart.

    python chordchart.py song.mp3
    python chordchart.py song.m4a --separate --capo 2

Writes <song>.chords.txt (the chart), <song>.lab (raw timings) and <song>.chords.csv
next to the audio file, or into --out-dir. With --json it also writes <song>.chords.json;
with --chordpro, <song>.cho.
"""
import argparse  # noqa: F401  (tests build Namespaces through chordchart.argparse)
import os
import sys
import time

from chordlib.analysis import analyze
from chordlib.audio import AudioDecodeError
from chordlib.outputs import build_outputs
from chordlib.options import (  # noqa: F401  (validators re-exported for callers)
    beats_per_bar, build_parser, capo_fret, key_name, non_negative_float, positive_int,
    semitone_shift)


def main(argv=None):
    p = build_parser()
    args = p.parse_args(argv)

    failed = False
    for path in args.audio:
        if not os.path.isfile(path):
            print("File not found: %s" % path, file=sys.stderr)
            failed = True
            continue
        try:
            process(path, args)
        except AudioDecodeError as exc:
            print("Error: %s" % exc, file=sys.stderr)
            failed = True
    return 1 if failed else 0


def process(path, args):
    t0 = time.time()
    title = os.path.basename(path)
    print("== %s" % title, file=sys.stderr)

    result = analyze(path, args)
    for note in result.notes:
        print(note, file=sys.stderr)

    files = build_outputs(result, args)
    text = files[".chords.txt"]

    out_dir = args.out_dir or os.path.dirname(os.path.abspath(path))
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.join(out_dir, os.path.splitext(title)[0])
    with open(stem + ".chords.txt", "w", encoding="utf-8") as f:
        f.write(text)
    with open(stem + ".lab", "w") as f:
        f.write(files[".lab"])
    with open(stem + ".chords.csv", "w", newline="") as f:
        f.write(files[".chords.csv"])
    saved = ".chords.txt / .chords.csv / .lab"
    for suffix in (".chords.json", ".cho"):
        if suffix in files:
            with open(stem + suffix, "w", encoding="utf-8") as f:
                f.write(files[suffix])
            saved += " / " + suffix

    print(text)
    print("Saved: %s%s  (%.0fs)" % (stem, saved, time.time() - t0), file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
