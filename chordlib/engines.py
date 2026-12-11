"""Chord recognition engines.

Each engine returns (probs, frame_seconds, labels):
  probs         numpy array [frames, n_labels], per-frame chord probabilities
  frame_seconds duration of one frame in seconds
  labels        list of chord labels in Harte syntax ("C", "A:min", "G:7", "N"...)
"""
import os
import sys
import urllib.request

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(HERE, "models")
BTC_URL = "https://github.com/jayg996/BTC-ISMIR19/raw/master/test/{}"

ROOTS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
BTC_QUALITIES = ["min", "maj", "dim", "aug", "min6", "maj6", "min7", "minmaj7",
                 "maj7", "7", "dim7", "hdim7", "sus2", "sus4"]

BTC_CONFIG = dict(feature_size=144, timestep=108, input_dropout=0.2, layer_dropout=0.2,
                  attention_dropout=0.2, relu_dropout=0.2, num_layers=8, num_heads=4,
                  hidden_size=128, total_key_depth=128, total_value_depth=128,
                  filter_size=128, loss="ce", probs_out=False)


def btc_labels(large_voca):
    if not large_voca:
        labels = []
        for r in ROOTS:
            labels += [r, r + ":min"]
        return labels + ["N"]
    labels = []
    for i in range(168):
        r, q = ROOTS[i // 14], BTC_QUALITIES[i % 14]
        labels.append(r if q == "maj" else r + ":" + q)
    return labels + ["X", "N"]


def _fetch_weights(fname):
    os.makedirs(MODEL_DIR, exist_ok=True)
    path = os.path.join(MODEL_DIR, fname)
    if not os.path.exists(path):
        url = BTC_URL.format(fname)
        print("Downloading BTC model weights (~12 MB, one time): %s" % url, file=sys.stderr)
        tmp = path + ".part"
        urllib.request.urlretrieve(url, tmp)
        os.replace(tmp, path)
    return path


def btc_recognize(y, sr, large_voca=True):
    """BTC (Bi-directional Transformer for Chord recognition, Park et al., ISMIR 2019)."""
    import librosa
    import torch
    from .btc.btc_model import BTC_model

    labels = btc_labels(large_voca)
    cfg = dict(BTC_CONFIG, num_chords=len(labels))
    fname = "btc_model_large_voca.pt" if large_voca else "btc_model.pt"
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    ckpt = torch.load(_fetch_weights(fname), map_location=device, weights_only=False)
    model = BTC_model(config=cfg).to(device)
    model.load_state_dict(ckpt["model"])
    model.eval()

    # Features exactly as in the original repo: log-CQT computed in 10 s chunks.
    inst_len, hop = 10.0, 2048
    chunk = int(sr * inst_len)
    feats = []
    for start in range(0, len(y), chunk):
        seg = y[start:start + chunk]
        if len(seg) < hop:
            break
        feats.append(librosa.cqt(seg, sr=sr, n_bins=144, bins_per_octave=24, hop_length=hop))
    feat = np.log(np.abs(np.concatenate(feats, axis=1)) + 1e-6).T
    feat = (feat - ckpt["mean"]) / ckpt["std"]

    n = cfg["timestep"]
    n_frames = feat.shape[0]
    pad = (-n_frames) % n
    feat = np.pad(feat, ((0, pad), (0, 0)))
    x = torch.tensor(feat, dtype=torch.float32, device=device).unsqueeze(0)
    probs = []
    with torch.no_grad():
        for t in range(feat.shape[0] // n):
            h, _ = model.self_attn_layers(x[:, t * n:(t + 1) * n, :])
            logits = model.output_layer.output_projection(h)
            probs.append(torch.softmax(logits, -1).squeeze(0).cpu().numpy())
    probs = np.concatenate(probs)[:n_frames]
    return probs, inst_len / n, labels


def simple_recognize(y, sr):
    """Lightweight fallback: chroma + major/minor templates. No PyTorch needed.

    Much less accurate than BTC, but fine for simple pop/folk songs.
    """
    import librosa

    hop = 2048
    yh = librosa.effects.harmonic(y)
    chroma = librosa.feature.chroma_cqt(y=yh, sr=sr, hop_length=hop, bins_per_octave=36)
    chroma = librosa.decompose.nn_filter(chroma, aggregate=np.median, metric="cosine")
    labels, templates = [], []
    for i, r in enumerate(ROOTS):
        for q, iv in (("", (0, 4, 7)), (":min", (0, 3, 7))):
            t = np.zeros(12)
            t[[(i + k) % 12 for k in iv]] = [1.0, 0.8, 0.9]
            labels.append(r + q)
            templates.append(t / np.linalg.norm(t))
    templates = np.array(templates)
    c = chroma / (np.linalg.norm(chroma, axis=0, keepdims=True) + 1e-9)
    sim = templates @ c                                   # [24, frames]
    energy = np.sqrt(np.mean(librosa.feature.rms(y=y, hop_length=hop) ** 2, axis=0))
    energy = energy[: sim.shape[1]]
    no_chord = np.where(energy < 0.01 * energy.max(), 1.0, 0.3)[None, :]
    scores = np.vstack([sim, no_chord]) * 12.0
    probs = np.exp(scores - scores.max(axis=0))
    probs /= probs.sum(axis=0)
    return probs.T, hop / sr, labels + ["N"]
