"""Audio loading and optional stem separation."""
import glob
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np

SR = 22050
# A portable ffmpeg unpacked anywhere under <project>/tools/ is found without PATH
# changes, e.g. tools/ffmpeg-9.1-essentials_build/.../bin/ffmpeg.exe.
TOOLS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")


def find_ffmpeg():
    """Path of the ffmpeg to use, or None.

    Order: the CHORDCHART_FFMPEG environment variable (path to the program),
    ffmpeg on PATH, then the newest ffmpeg found under the project's tools/ folder.
    """
    env = os.environ.get("CHORDCHART_FFMPEG")
    if env and os.path.isfile(env):
        return env
    on_path = shutil.which("ffmpeg")
    if on_path:
        return on_path
    names = ("ffmpeg.exe", "ffmpeg") if os.name == "nt" else ("ffmpeg",)
    found = [f for name in names
             for f in glob.glob(os.path.join(TOOLS_DIR, "**", name), recursive=True)
             if os.path.isfile(f)]
    return max(found, key=os.path.getmtime) if found else None


class AudioDecodeError(Exception):
    """The audio file exists but could not be decoded."""


def load_audio(path, sr=SR):
    """Load any audio file (mp3, wav, m4a, webm, opus, flac...) as mono float32.

    Uses ffmpeg when available (see find_ffmpeg; handles every format YouTube
    downloads come in), otherwise falls back to librosa. Raises AudioDecodeError if neither can
    decode the file.
    """
    ffmpeg = find_ffmpeg()
    if ffmpeg:
        cmd = [ffmpeg, "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr),
               "-f", "f32le", "-"]
        out = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if out.returncode == 0 and out.stdout:
            return np.frombuffer(out.stdout, dtype=np.float32).copy(), sr
        sys.stderr.write("ffmpeg could not decode the file, trying librosa: %s\n"
                         % out.stderr.decode(errors="ignore").strip())
    import librosa
    try:
        y, _ = librosa.load(path, sr=sr, mono=True)
    except Exception as exc:
        reason = str(exc) or type(exc).__name__
        raise AudioDecodeError("could not decode %s: %s" % (path, reason)) from exc
    return y.astype(np.float32), sr


def separate_harmonic_stems(path, model="htdemucs", keep_dir=None):
    """Run Demucs and return (audio, sr) of bass + other (+ piano/guitar) mixed together.

    Vocals and drums are removed, which usually makes chord recognition cleaner
    on busy mixes. Needs `pip install -r requirements-separation.txt`.
    """
    try:
        import demucs  # noqa: F401
    except ImportError:
        raise SystemExit("Demucs is not installed. Run:  pip install -r requirements-separation.txt")

    out_root = keep_dir or tempfile.mkdtemp(prefix="chordchart_")
    print("Separating stems with Demucs (%s). This can take a few minutes on CPU..." % model,
          file=sys.stderr)
    cmd = [sys.executable, "-m", "demucs", "-n", model, "-o", out_root, path]
    res = subprocess.run(cmd)
    if res.returncode != 0:
        raise SystemExit("Demucs failed (exit code %d)." % res.returncode)

    name = os.path.splitext(os.path.basename(path))[0]
    stem_dir = os.path.join(out_root, model, name)
    keep = [s for s in ("bass", "other", "piano", "guitar")
            if os.path.exists(os.path.join(stem_dir, s + ".wav"))]
    if not keep:
        raise SystemExit("Demucs ran but no stems were found in %s" % stem_dir)

    mix = None
    for s in keep:
        y, sr = load_audio(os.path.join(stem_dir, s + ".wav"))
        mix = y if mix is None else mix[:len(y)] + y[:len(mix)]
    mix /= max(1e-6, float(np.max(np.abs(mix))))

    if keep_dir:
        import soundfile as sf
        sf.write(os.path.join(stem_dir, "harmonic_mix.wav"), mix, SR)
        print("Stems kept in %s" % stem_dir, file=sys.stderr)
    else:
        shutil.rmtree(out_root, ignore_errors=True)
    print("Using stems: %s" % ", ".join(keep), file=sys.stderr)
    return mix, SR
