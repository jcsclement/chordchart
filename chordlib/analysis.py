"""Audio -> chord analysis, without printing or writing files.

analyze(path, args) runs audio loading, chord recognition, smoothing, key
guessing and bar detection and returns an AnalysisResult that renderers and
writers (the CLI, future exporters) can consume.
"""
import json
import math
import os
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from chordlib import chart
from chordlib.audio import load_audio, separate_harmonic_stems

Segment = Tuple[float, float, str]


@dataclass
class AnalysisResult:
    title: str                      # file name of the analysed audio
    engine: str                     # human-readable engine description
    length: float                   # audio length in seconds
    tempo: Optional[float]          # BPM, None when bar detection was skipped
    beats_per_bar: int
    key: Optional[str]              # guessed key label, e.g. "G" or "E:min"
    bars: List[float]               # bar start times in seconds (empty if none)
    segments: List[Segment]         # simplified (merged, reduced) segments
    raw_segments: List[Segment]     # smoothed recognizer output before merging
    meter_src: str = "auto-detected"
    key_set: bool = False           # True when the key came from --key, not the guess
    key_flats: Optional[bool] = None  # --key spelling: True = b, False = #, None = convention
    notes: List[str] = field(default_factory=list)  # messages for the user, e.g. engine fallback


def _json_number(value):
    """Plain float for JSON (numpy scalars included); None for missing or non-finite."""
    if value is None:
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def _json_segments(segments):
    return [{"start": _json_number(s), "end": _json_number(e), "chord": str(lab)}
            for s, e, lab in segments]


def result_to_dict(result):
    """Return a JSON-ready dict of an AnalysisResult.

    Chord and key labels are kept exactly as analyze() returned them (e.g. "G:7",
    "E:min", "N"), so the data is independent of display options like --capo or
    --transpose. Numbers are plain floats; a missing tempo or key is None.
    """
    return {
        "title": result.title,
        "engine": result.engine,
        "length": _json_number(result.length),
        "tempo": _json_number(result.tempo),
        "beats_per_bar": int(result.beats_per_bar),
        "key": result.key,
        "bars": [_json_number(b) for b in result.bars],
        "segments": _json_segments(result.segments),
        "raw_segments": _json_segments(result.raw_segments),
    }


def result_to_json(result):
    """Serialise an AnalysisResult as JSON text (see result_to_dict)."""
    return json.dumps(result_to_dict(result), indent=2, ensure_ascii=False,
                      allow_nan=False) + "\n"


def torch_available():
    try:
        import torch  # noqa: F401
    except ImportError:
        return False
    return True


def detect_beats(y, sr):
    """Return (tempo_bpm, beat_times_sec) using librosa's beat tracker."""
    import librosa
    import numpy as np
    tempo, beat_frames = librosa.beat.beat_track(y=y, sr=sr, hop_length=512)
    tempo = float(np.atleast_1d(tempo)[0])
    beats = librosa.frames_to_time(beat_frames, sr=sr, hop_length=512)
    return tempo, beats


def analyze(path, args):
    """Analyse one audio file. Uses args.engine, vocab, level, separate,
    keep_stems, smoothing, min_dur, beats_per_bar, no_bars and key (optional:
    a key name such as 'Bb' or 'F#m' that replaces the guessed key)."""
    title = os.path.basename(path)
    notes = []

    if args.separate:
        y, sr = separate_harmonic_stems(path, keep_dir=args.keep_stems)
    else:
        y, sr = load_audio(path)
    length = len(y) / sr

    engine = args.engine
    if engine == "btc" and not torch_available():
        notes.append("PyTorch not installed: falling back to the simple engine.")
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
        y_orig = y if not args.separate else load_audio(path)[0]
        tempo, beats = detect_beats(y_orig, sr)
        bars, bpb = chart.bar_grid(beats, args.beats_per_bar, length, segs)

    key_text = getattr(args, "key", None)
    if key_text:
        key, key_flats = chart.parse_key(key_text)
    else:
        key, key_flats = chart.guess_key(segs), None

    return AnalysisResult(
        title=title, engine=engine_name, length=length, tempo=tempo,
        beats_per_bar=bpb, key=key, bars=bars,
        segments=segs, raw_segments=raw,
        meter_src="auto-detected" if not args.beats_per_bar else "set by you",
        key_set=bool(key_text), key_flats=key_flats,
        notes=notes)
