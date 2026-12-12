"""Turn frame-level chord probabilities into a readable chord chart."""
import os

import numpy as np

ROOTS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLATS = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
# Keys conventionally written with flats
FLAT_KEYS = {"F", "A#", "D#", "G#", "C#", "D:min", "G:min", "C:min", "F:min", "A#:min", "D#:min"}

QUALITY_DISPLAY = {"maj": "", "min": "m", "dim": "dim", "aug": "aug", "min6": "m6", "maj6": "6",
                   "min7": "m7", "minmaj7": "m(maj7)", "maj7": "maj7", "7": "7", "dim7": "dim7",
                   "hdim7": "m7b5", "sus2": "sus2", "sus4": "sus4"}
# For --level beginner: reduce every chord to a basic triad shape
QUALITY_TRIAD = {"maj": "maj", "min": "min", "dim": "dim", "aug": "aug", "min6": "min",
                 "maj6": "maj", "min7": "min", "minmaj7": "min", "maj7": "maj", "7": "maj",
                 "dim7": "dim", "hdim7": "dim", "sus2": "sus2", "sus4": "sus4"}


# ---------------------------------------------------------------- labels

def parse(label):
    """'A:min7' -> (9, 'min7'); 'C' -> (0, 'maj'); 'N'/'X' -> (None, label)."""
    if label in ("N", "X"):
        return None, label
    root, _, q = label.partition(":")
    return ROOTS.index(root), (q or "maj")


_KEY_LETTERS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_KEY_MAJOR = ("", "maj", "major", ":maj")
_KEY_MINOR = ("min", "minor", ":min")


def parse_key(text):
    """Parse a key name typed by the user, e.g. 'Bb', 'F#m', 'C', 'A minor'.

    Returns (label, flats): label in guess_key()'s form ('A#', 'F#:min') and
    flats True/False when the user wrote b/#, or None for a natural root (use
    the usual convention). Raises ValueError for anything else.
    """
    s = text.strip()
    if not s or s[0].upper() not in _KEY_LETTERS:
        raise ValueError(text)
    root = _KEY_LETTERS[s[0].upper()]
    rest, flats = s[1:], None
    if rest[:1] in ("#", "b"):
        flats = rest[0] == "b"
        root += -1 if flats else 1
        rest = rest[1:]
        if (s[0].upper() + ("b" if flats else "#")) in ("Cb", "Fb", "E#", "B#"):
            raise ValueError(text)
    suffix = rest.strip()
    if suffix == "m" or suffix.lower() in _KEY_MINOR:
        mode = ":min"
    elif suffix.lower() in _KEY_MAJOR:
        mode = ""
    else:
        raise ValueError(text)
    return ROOTS[root % 12] + mode, flats


def transpose_label(label, semitones):
    """Shift a chord or key label: ('A:min7', 2) -> 'B:min7'; 'N'/'X' unchanged."""
    root, q = parse(label)
    if root is None or not semitones:
        return label
    _, sep, _ = label.partition(":")
    return ROOTS[(root + semitones) % 12] + (sep + q if sep else "")


def transpose_segments(segs, semitones):
    """New [start, end, label] list with every label shifted; input is not modified."""
    return [[s, e, transpose_label(lab, semitones)] for s, e, lab in segs]


def display(label, transpose=0, flats=False, beginner=False):
    root, q = parse(label)
    if root is None:
        return "N.C." if q == "N" else "?"
    if beginner:
        q = QUALITY_TRIAD.get(q, q)
    names = FLATS if flats else ROOTS
    return names[(root + transpose) % 12] + QUALITY_DISPLAY.get(q, q)


# scale degree names for each semitone above the tonic
DEGREES = ["1", "b2", "2", "b3", "3", "4", "b5", "5", "b6", "6", "b7", "7"]


def nashville(label, key, beginner=False):
    """Nashville number of a chord relative to a key, the key's tonic being 1.

    ('A:min', 'C') -> '6m'; ('G:7', 'C') -> '5(7)'; ('C', 'A:min') -> 'b3'.
    A quality starting with a digit is bracketed so it cannot be read as part
    of the number. 'N' -> 'N.C.', 'X' -> '?'.
    """
    root, q = parse(label)
    if root is None:
        return "N.C." if q == "N" else "?"
    if beginner:
        q = QUALITY_TRIAD.get(q, q)
    tonic, _ = parse(key)
    suffix = QUALITY_DISPLAY.get(q, q)
    if suffix[:1].isdigit():
        suffix = "(%s)" % suffix
    return DEGREES[(root - tonic) % 12] + suffix


# ---------------------------------------------------------------- decoding

def viterbi(probs, switch_penalty=6.0):
    """Most likely chord sequence with a fixed cost for changing chord.

    Removes the flicker of frame-by-frame predictions without blurring real changes.
    """
    logp = np.log(probs + 1e-9)
    T, K = logp.shape
    score = logp[0].copy()
    back = np.zeros((T, K), dtype=np.int32)
    for t in range(1, T):
        best_prev = int(np.argmax(score))
        stay = score
        switch = score[best_prev] - switch_penalty
        back[t] = np.where(stay >= switch, np.arange(K), best_prev)
        score = np.maximum(stay, switch) + logp[t]
    path = np.empty(T, dtype=np.int32)
    path[-1] = int(np.argmax(score))
    for t in range(T - 1, 0, -1):
        path[t - 1] = back[t, path[t]]
    return path


def segments_from_path(path, frame_sec, labels, total_sec):
    segs = []
    start = 0
    for t in range(1, len(path) + 1):
        if t == len(path) or path[t] != path[start]:
            segs.append([start * frame_sec, min(t * frame_sec, total_sec), labels[path[start]]])
            start = t
    return segs


def merge_short(segs, min_dur):
    """Absorb chords shorter than min_dur into a neighbour, then merge repeats."""
    segs = [list(s) for s in segs]
    changed = True
    while changed and len(segs) > 1:
        changed = False
        durs = [e - s for s, e, _ in segs]
        i = int(np.argmin(durs))
        if durs[i] < min_dur:
            if i == 0:
                j = 1
            elif i == len(segs) - 1:
                j = i - 1
            else:
                j = i - 1 if durs[i - 1] >= durs[i + 1] else i + 1
            lo, hi = min(i, j), max(i, j)
            label = segs[j][2]
            segs[lo:hi + 1] = [[segs[lo][0], segs[hi][1], label]]
            changed = True
    out = []
    for s in segs:
        if out and out[-1][2] == s[2]:
            out[-1][1] = s[1]
        else:
            out.append(s)
    return out


def reduce_labels(segs, beginner):
    if not beginner:
        return segs
    out = []
    for s, e, lab in segs:
        root, q = parse(lab)
        if root is not None:
            q2 = QUALITY_TRIAD.get(q, q)
            lab = ROOTS[root] + ("" if q2 == "maj" else ":" + q2)
        if out and out[-1][2] == lab:
            out[-1][1] = e
        else:
            out.append([s, e, lab])
    return out


# ---------------------------------------------------------------- analysis

MAJOR_DEG = {0: "maj", 2: "min", 4: "min", 5: "maj", 7: "maj", 9: "min", 11: "dim"}


def guess_key(segs):
    """Score the 24 keys by how much time is spent on their diatonic triads."""
    best, best_score = None, -1.0
    for tonic in range(12):
        for mode in ("maj", "min"):
            rel = tonic if mode == "maj" else (tonic + 3) % 12
            score = 0.0
            for s, e, lab in segs:
                root, q = parse(lab)
                if root is None:
                    continue
                tri = QUALITY_TRIAD.get(q, q)
                deg = (root - rel) % 12
                if deg in MAJOR_DEG and MAJOR_DEG[deg] == tri:
                    w = 1.0
                    if root == tonic and tri == mode:
                        w = 1.6   # tonic chord
                    score += (e - s) * w
            if score > best_score:
                best, best_score = (ROOTS[tonic] + ("" if mode == "maj" else ":min")), score
    return best


def _downbeat_phase(beats, bpb, changes, tol):
    """Best downbeat phase and its score (share of chord changes on beat 1, minus chance)."""
    if not len(changes):
        return 0, 0.0
    best_ph, best = 0, -1.0
    for ph in range(bpb):
        downs = beats[ph::bpb]
        d = np.min(np.abs(changes[:, None] - downs[None, :]), axis=1)
        frac = float(np.mean(d < tol))
        if frac > best:
            best_ph, best = ph, frac
    return best_ph, best - 1.0 / bpb


def bar_grid(beats, beats_per_bar, total_sec, segs=None):
    """Bar start times from beat times. Returns (bars, beats_per_bar).

    The downbeat is the beat phase where most chord changes land, since chords
    usually change on beat 1. beats_per_bar=0 means auto-detect 3/4 vs 4/4.
    """
    beats = np.asarray(beats, dtype=float)
    if len(beats) < 8:
        return [], beats_per_bar or 4
    beat_period = float(np.median(np.diff(beats)))
    # extend the beat grid back to the start if the tracker started late
    while beats[0] - beat_period > -0.3 * beat_period:
        beats = np.insert(beats, 0, max(0.0, beats[0] - beat_period))
    changes = np.array([s for s, _, _ in (segs or [])[1:]])
    tol = 0.35 * beat_period
    options = [beats_per_bar] if beats_per_bar else [4, 3]
    scored = [(_downbeat_phase(beats, b, changes, tol), b) for b in options]
    (phase, score), bpb = max(scored, key=lambda x: x[0][1] + (0.05 if x[1] == 4 else 0))
    bars = list(beats[phase::bpb])
    if bars[0] > 0.3 * beat_period:
        bars.insert(0, 0.0)  # pickup / intro before the first full bar
    period = float(np.median(np.diff(bars[1:])))
    while bars[-1] + period <= total_sec + 1e-6:
        bars.append(bars[-1] + period)
    return bars, bpb


def chords_in_span(segs, a, b):
    """Chords sounding in [a, b) with their durations, in time order."""
    out = []
    for s, e, lab in segs:
        ov = min(b, e) - max(a, s)
        if ov > 0:
            if out and out[-1][0] == lab:
                out[-1][1] += ov
            else:
                out.append([lab, ov])
    return out


def bar_contents(segs, a, b):
    """One or two chords for a bar (two when the bar is clearly split)."""
    parts = chords_in_span(segs, a, b)
    length = b - a
    big = [p for p in parts if p[1] >= 0.3 * length]
    if not big:
        big = [max(parts, key=lambda p: p[1])] if parts else [["N", length]]
    return [p[0] for p in big[:2]]


# ---------------------------------------------------------------- rendering

def fmt_time(t):
    m, s = divmod(t, 60)
    return "%d:%04.1f" % (m, s)


def _bar_rows(cells, bars, bars_per_line, compact=False):
    """Bar-view lines, bars_per_line cells each.

    compact=True collapses each run of consecutive lines with the same chords
    into its first line, marked x2, x3 and so on.
    """
    width = max(8, max(len(c) for c in cells) + 2) if cells else 8
    rows = []  # [first bar index, cells, repeat count]
    for i in range(0, len(cells), bars_per_line):
        row = cells[i:i + bars_per_line]
        if compact and rows and rows[-1][1] == row:
            rows[-1][2] += 1
        else:
            rows.append([i, row, 1])
    lines = []
    for i, row, count in rows:
        line = "%s  bar %3d  | %s|" % (fmt_time(bars[i]), i + 1,
                                      "| ".join(c.ljust(width) for c in row))
        lines.append(line + ("  x%d" % count if count > 1 else ""))
    return lines


def _spelling(info, transpose):
    """(shape_key, flats for chord shapes, flats for the sounding key)."""
    kr, kq = parse(info["key"])
    shape_key = ROOTS[(kr + transpose) % 12] + ("" if kq == "maj" else ":min")
    flats = shape_key in FLAT_KEYS
    # a key set with --key may carry the user's own sharp/flat spelling
    key_flats = info.get("key_flats")
    if key_flats is None:
        key_flats = info["key"] in FLAT_KEYS
    elif not transpose:
        flats = key_flats
    return shape_key, flats, key_flats


def render_chordpro(segs, bars, info, transpose=0, bars_per_line=4, beginner=False):
    """ChordPro text: title, key, tempo and capo directives, then one line of
    bracketed chords per bar-view row (bars separated by |).

    Chord names are spelled as in the text chart (capo shapes when transpose
    is set); the key directive is the sounding key. Without bars, the
    simplified chords are listed bars_per_line to a line.
    """
    shape_key, flats, key_flats = _spelling(info, transpose)
    name = lambda lab: "[%s]" % display(lab, transpose, flats, beginner)
    L = ["{title: %s}" % (os.path.splitext(info["title"])[0] or info["title"])]
    L.append("{key: %s}" % display(info["key"], 0, key_flats))
    if info.get("tempo"):
        L.append("{tempo: %d}" % round(info["tempo"]))
    if info.get("capo"):
        L.append("{capo: %d}" % info["capo"])
    L.append("")
    if bars:
        cells = [" ".join(name(c) for c in bar_contents(segs, bars[i], bars[i + 1]))
                 for i in range(len(bars) - 1)]
        for i in range(0, len(cells), bars_per_line):
            L.append("| %s |" % " | ".join(cells[i:i + bars_per_line]))
    else:
        chords = [name(lab) for _, _, lab in segs]
        for i in range(0, len(chords), bars_per_line):
            L.append(" ".join(chords[i:i + bars_per_line]))
    return "\n".join(L) + "\n"


def render(segs, raw_segs, bars, info, transpose=0, bars_per_line=4, beginner=False,
           numbers=False, compact=False):
    shape_key, flats, key_flats = _spelling(info, transpose)
    name = lambda lab: display(lab, transpose, flats, beginner)

    time_on = {}
    for s, e, lab in segs:
        n = name(lab)
        if n not in ("N.C.", "?"):
            time_on[n] = time_on.get(n, 0.0) + (e - s)
    used = sorted(time_on, key=lambda n: -time_on[n])

    L = []
    L.append("CHORD CHART  -  %s" % info["title"])
    L.append("=" * 72)
    L.append("Engine      : %s" % info["engine"])
    L.append("Length      : %s" % fmt_time(info["length"]))
    if info.get("tempo"):
        L.append("Tempo       : ~%d BPM, %d/4 (%s)" % (round(info["tempo"]), info["beats_per_bar"], info["meter_src"]))
    L.append("%s : %s" % ("Key (set)  " if info.get("key_set") else "Key (guess)",
                          display(info["key"], 0, key_flats)))
    if info.get("transposed"):
        L.append("Transposed  : %+d semitones (chords and key below are shifted)"
                 % info["transposed"])
    if transpose:
        L.append("Capo        : %d  (chord names below are the SHAPES to play, in %s)"
                 % (info["capo"], display(shape_key, 0, flats)))
    L.append("Chords used : %s" % "  ".join(used))
    L.append("              (most-played first)")
    L.append("")

    if bars:
        L.append("BAR VIEW  (each | ... | is one bar; two names = chord change mid-bar)")
        L.append("-" * 72)
        contents = [bar_contents(segs, bars[i], bars[i + 1]) for i in range(len(bars) - 1)]
        cells = [" ".join(name(c) for c in bar) for bar in contents]
        L.extend(_bar_rows(cells, bars, bars_per_line, compact))
        L.append("")
        if numbers:
            # numbers are relative, so they are the same for the sounding key and capo shapes
            L.append("NUMBER VIEW  (Nashville numbers, 1 = %s)"
                     % display(info["key"], 0, key_flats))
            L.append("-" * 72)
            cells = [" ".join(nashville(c, info["key"], beginner) for c in bar)
                     for bar in contents]
            L.extend(_bar_rows(cells, bars, bars_per_line, compact))
            L.append("")

    L.append("SIMPLIFIED TIMELINE  (repeated chords merged, blips under %.1fs removed)"
             % info["min_dur"])
    L.append("-" * 72)
    for s, e, lab in segs:
        L.append("%8s - %8s   %-10s (%.1fs)" % (fmt_time(s), fmt_time(e), name(lab), e - s))
    L.append("")
    L.append("Raw model output had %d chord changes; the simplified view has %d."
             % (len(raw_segs), len(segs)))
    L.append("Automatic transcription: always check by ear before teaching from it.")
    return "\n".join(L) + "\n"
