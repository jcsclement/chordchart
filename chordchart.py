#!/usr/bin/env python3
"""chordchart: turn an audio file into a readable chord chart.

    python chordchart.py song.mp3
    python chordchart.py song.m4a --separate --capo 2

Writes <song>.chords.txt (the chart), <song>.lab (raw timings) and <song>.chords.csv
next to the audio file, or into --out-dir.
"""
import argparse
import csv
import math
import os
import sys
import time

from chordlib import chart
from chordlib.audio import load_audio, separate_harmonic_stems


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


def main(argv=None):
    p = argparse.ArgumentParser(description="Audio file -> chord chart (BTC chord recognition).")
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
    p.add_argument("--min-dur", type=non_negative_float, default=0.6,
                   help="chords shorter than this many seconds are merged away (default 0.6)")
    p.add_argument("--smoothing", type=non_negative_float, default=6.0,
                   help="higher = fewer, steadier chord changes (default 6)")
    p.add_argument("--beats-per-bar", type=beats_per_bar, default=0,
                   help="2-12, e.g. 3 or 4; default 0 = auto-detect 3/4 vs 4/4")
    p.add_argument("--bars-per-line", type=positive_int, default=4)
    p.add_argument("--no-bars", action="store_true", help="skip beat tracking and the bar view")
    p.add_argument("--out-dir", help="where to write results (default: next to the audio file)")
    args = p.parse_args(argv)

    for path in args.audio:
        if not os.path.isfile(path):
            print("File not found: %s" % path, file=sys.stderr)
            continue
        process(path, args)


def process(path, args):
    t0 = time.time()
    title = os.path.basename(path)
    print("== %s" % title, file=sys.stderr)

    if args.separate:
        y, sr = separate_harmonic_stems(path, keep_dir=args.keep_stems)
    else:
        y, sr = load_audio(path)
    length = len(y) / sr

    engine = args.engine
    if engine == "btc":
        try:
            import torch  # noqa: F401
        except ImportError:
            print("PyTorch not installed: falling back to the simple engine.", file=sys.stderr)
            engine = "simple"
    from chordlib import engines
    if engine == "btc":
        probs, frame_sec, labels = engines.btc_recognize(y, sr, large_voca=(args.vocab == "full"))
        engine_name = "BTC transformer (%s vocabulary)" % ("170-chord" if args.vocab == "full" else "major/minor")
    else:
        probs, frame_sec, labels = engines.simple_recognize(y, sr)
        engine_name = "simple chroma templates (major/minor)"
    if args.separate:
        engine_name += ", Demucs stems: bass+other"

    path_idx = chart.viterbi(probs, args.smoothing)
    raw = chart.segments_from_path(path_idx, frame_sec, labels, length)
    segs = chart.merge_short(raw, args.min_dur)
    segs = chart.reduce_labels(segs, args.level == "beginner")

    tempo, bars, bpb = None, [], args.beats_per_bar or 4
    if not args.no_bars:
        import librosa
        import numpy as np
        y_orig = y if not args.separate else load_audio(path)[0]
        tempo, beat_frames = librosa.beat.beat_track(y=y_orig, sr=sr, hop_length=512)
        tempo = float(np.atleast_1d(tempo)[0])
        beats = librosa.frames_to_time(beat_frames, sr=sr, hop_length=512)
        bars, bpb = chart.bar_grid(beats, args.beats_per_bar, length, segs)

    info = dict(title=title, engine=engine_name, length=length, tempo=tempo,
                beats_per_bar=bpb, meter_src="auto-detected" if not args.beats_per_bar else "set by you",
                key=chart.guess_key(segs),
                capo=args.capo, min_dur=args.min_dur)
    text = chart.render(segs, raw, bars, info, transpose=-args.capo,
                        bars_per_line=args.bars_per_line, beginner=args.level == "beginner")

    out_dir = args.out_dir or os.path.dirname(os.path.abspath(path))
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.join(out_dir, os.path.splitext(title)[0])
    with open(stem + ".chords.txt", "w", encoding="utf-8") as f:
        f.write(text)
    with open(stem + ".lab", "w") as f:
        for s, e, lab in raw:
            f.write("%.3f %.3f %s\n" % (s, e, lab))
    with open(stem + ".chords.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["start_sec", "end_sec", "chord", "chord_as_played"])
        for s, e, lab in segs:
            w.writerow(["%.2f" % s, "%.2f" % e, chart.display(lab),
                        chart.display(lab, -args.capo, beginner=args.level == "beginner")])

    print(text)
    print("Saved: %s.chords.txt / .chords.csv / .lab  (%.0fs)" % (stem, time.time() - t0),
          file=sys.stderr)


if __name__ == "__main__":
    main()
