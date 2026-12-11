"""Synthesize a short test song with a known chord progression (no copyright issues).

Progression, 96 BPM, 4/4, one chord per bar:
  Verse  : | G | D | Em | C |  x2
  Chorus : | C | G | D | D7 |  | Am7 | C | Dsus4 D | G |
"""
import sys
import numpy as np
import soundfile as sf

SR = 22050
BPM = 96
BEAT = 60 / BPM
NOTE = {n: i for i, n in enumerate(["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"])}
SHAPES = {"": [0, 4, 7], "m": [0, 3, 7], "7": [0, 4, 7, 10], "m7": [0, 3, 7, 10], "sus4": [0, 5, 7]}

def chord(name):
    root = name[:2] if len(name) > 1 and name[1] == "#" else name[:1]
    return NOTE[root], SHAPES[name[len(root):]]

def tone(freq, dur, decay=1.8, harmonics=(1, .5, .33, .25, .15)):
    t = np.arange(int(dur * SR)) / SR
    y = sum(a * np.sin(2 * np.pi * freq * (k + 1) * t) for k, a in enumerate(harmonics))
    return y * np.exp(-decay * t) * np.minimum(1, t * 200)

def midi_hz(m):
    return 440 * 2 ** ((m - 69) / 12)

bars = (["G", "D", "Em", "C"] * 2 + ["C", "G", "D", "D7", "Am7", "C", ("Dsus4", "D"), "G"])
total = len(bars) * 4 * BEAT + 2
out = np.zeros(int(total * SR))

def add(y, at):
    i = int(at * SR)
    n = min(len(y), len(out) - i)
    out[i:i + n] += y[:n]

for b, item in enumerate(bars):
    halves = item if isinstance(item, tuple) else (item, item)
    for h, name in enumerate(halves):
        root, iv = chord(name)
        for beat in range(2):
            at = (b * 4 + h * 2 + beat) * BEAT
            # strummed chord, mid register
            for k, i in enumerate(iv):
                add(0.18 * tone(midi_hz(60 + (root + i) % 12 - (12 if (root + i) % 12 > 7 else 0)), BEAT * 1.4),
                    at + 0.012 * k)
            # bass on every beat
            add(0.35 * tone(midi_hz(36 + root), BEAT, decay=3, harmonics=(1, .4, .2)), at)
            # hi-hat-ish noise click
            add(0.04 * np.random.randn(int(0.03 * SR)) * np.linspace(1, 0, int(0.03 * SR)), at)
out /= np.abs(out).max() * 1.1
sf.write(sys.argv[1] if len(sys.argv) > 1 else "test_song.wav", out, SR)
print("expected bars:", bars)
