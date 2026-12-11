# BTC Transformer: Tech Stack and Mobile App Options

## Tech stack in this project

- **Model:** BTC, a bidirectional Transformer for chord recognition. The network is implemented in **PyTorch** in [`btc_model.py`](chordlib/btc/btc_model.py) and [`transformer_modules.py`](chordlib/btc/transformer_modules.py).
- **Audio processing:** **librosa** computes audio features; **NumPy** handles feature arrays. **soundfile** and optionally **ffmpeg** help load audio. See [`engines.py`](chordlib/engines.py) and [`audio.py`](chordlib/audio.py).
- **Model weights:** Included `.pt` checkpoint files in `chordlib/models/`; the model recognizes either 170 chord classes or a smaller major/minor vocabulary.
- **App around the model:** The current project is a Python command-line app, not a phone app.

## How BTC recognizes chords

1. Audio is converted to mono at 22,050 Hz.
2. Librosa computes a **logarithmic constant-Q transform (CQT)**: 144 frequency bins, with 24 bins per octave. This representation highlights musical pitches.
3. BTC processes the features in roughly **10-second windows**. Its 8 Transformer layers use 4 attention heads to examine relationships between frames in both time directions.
4. For each frame, the output layer predicts probabilities for chord labels. The app smooths those predictions into chord segments, then estimates bars and writes the chart.

Because it looks in both directions within each window, BTC is designed for analyzing recorded audio—not instant, zero-latency recognition. A live app could still work, but would need to wait for enough audio context before displaying stable chords.

## Taking it to a phone

**The simplest first version is a phone app with a server doing the analysis:**

```text
Phone app → upload/stream audio → Python backend running this project
          → chord results → phone chart
```

The backend can reuse the existing audio-processing and BTC code, while the app focuses on recording/importing audio and displaying chords. This is generally less work than porting the model and its audio feature pipeline to mobile. It does require a network connection and a privacy-conscious approach to handling recordings.

**For offline/on-device analysis**, you would need to port or replace both parts: the PyTorch model inference and the librosa CQT preprocessing. A mobile runtime such as ExecuTorch, or conversion to a platform format such as Core ML or ONNX, may be an option, but conversion compatibility and performance would need testing on actual devices. The checkpoint files are around 12 MB each, but that is only the model weights—not the complete app or runtime.

**Recommendation:** Build the first app with a Python backend and test accuracy, speed, and user experience. Consider on-device inference later if offline use or keeping all audio on the phone is a firm requirement.
