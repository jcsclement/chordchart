# chordchart

Turn an audio file into a readable chord chart: a bar-by-bar view you can teach from,
plus a timeline with timestamps. Runs locally on your computer (no GPU needed),
and reads mp3, wav, m4a, webm, opus and flac, the formats YouTube downloads come in.

```
CHORD CHART  -  test_song.mp3
========================================================================
Engine      : BTC transformer (170-chord vocabulary)
Tempo       : ~96 BPM, 4/4 (auto-detected)
Key (guess) : G
Chords used : D  C  G  Em  Am7

BAR VIEW
0:00.0  bar   1  | G       | D       | Em      | C       |
0:10.0  bar   5  | G       | D       | Em      | C       |
0:20.0  bar   9  | C       | G       | D       | D       |
0:30.0  bar  13  | Am7     | C       | D       | G       |
```

Chord recognition uses **BTC** (Bi-directional Transformer for Chord recognition,
Park et al., ISMIR 2019, MIT license). The model weights (2 x 12 MB) are included in
`chordlib/models/`, so nothing needs to be downloaded after setup.

## 1. One-time setup

You need **Python 3.10 or newer** and, ideally, **ffmpeg**.

| | Python | ffmpeg |
|---|---|---|
| macOS | `brew install python` or python.org | `brew install ffmpeg` |
| Windows | python.org installer (tick "Add to PATH") | `winget install ffmpeg` |
| Linux | usually installed | `sudo apt install ffmpeg` |

Then, in a terminal, inside this folder:

```bash
./setup.sh                 # macOS / Linux
setup.bat                  # Windows
```

This creates a private Python environment in `.venv/` and installs PyTorch, librosa and
soundfile (about 1 to 2 GB, mostly PyTorch). Add `--separate` to also install Demucs
(see below).

Manual alternative: `python3 -m venv .venv`, activate it, then `pip install -r requirements.txt`.

## 2. Run it

Activate the environment once per terminal session:

```bash
source .venv/bin/activate        # macOS / Linux
.venv\Scripts\activate           # Windows
```

Then:

```bash
python chordchart.py "~/Downloads/My Song.m4a"
```

The chart prints in the terminal and is saved next to the audio file:

- `My Song.chords.txt`: the chart (bar view + simplified timeline)
- `My Song.chords.csv`: simplified timeline for a spreadsheet
- `My Song.lab`: raw, unsimplified chord timings (standard .lab format, opens in Sonic Visualiser)

A 4-minute song takes about 10 seconds on a normal laptop.

## 3. Useful options

| Option | What it does |
|---|---|
| `--capo 2` | Shows the chord **shapes** to play with a capo on fret 2 |
| `--level beginner` | Reduces every chord to a basic triad (G7 to G, Am7 to Am, Dsus4 stays) |
| `--vocab majmin` | Uses the major/minor-only model (simpler, sometimes steadier) |
| `--separate` | Removes vocals and drums with Demucs first. Helps on busy mixes, takes a few minutes |
| `--keep-stems DIR` | With `--separate`, keeps the separated stems (handy for practice tracks) |
| `--beats-per-bar 3` | Forces 3/4 (default auto-detects 3/4 vs 4/4) |
| `--min-dur 1.0` | Hides chords shorter than 1 second (default 0.6) |
| `--smoothing 10` | Fewer, steadier chord changes (default 6; lower catches quick changes) |
| `--compact` | Collapses repeated bar-view lines into one line marked x2, x3... |
| `--out-dir charts/` | Where to save results |
| `--engine simple` | Lightweight fallback without PyTorch (major/minor only, less accurate) |

You can pass several files at once: `python chordchart.py songs/*.mp3 --out-dir charts/`.

## Web page (optional)

Prefer clicking to typing? Start the local web page:

```bash
python -m chordlib.web                  # add --engine simple without PyTorch, --port 8080 to change port
```

Then open <http://127.0.0.1:8000/> in your browser, pick an audio file and click
**Make chart**. The lead sheet (bar grid with key, tempo and chords used) appears on the
page; if the file can't be analysed, the error is shown there instead.

The server listens on 127.0.0.1 only, so other computers can't reach it, and it uses
only the Python standard library on top of the normal setup. Files up to 100 MB are
accepted. Each upload is saved to a temporary file for the analysis and deleted right
after. Press Ctrl+C in the terminal to stop the server.

## Stem separation (optional)

```bash
pip install -r requirements-separation.txt
python chordchart.py song.mp3 --separate
```

Demucs splits the song into drums, bass, vocals and other; chordchart keeps bass + other
for chord recognition. The Demucs model (~80 MB) downloads automatically on first use.

## How it works

```mermaid
flowchart TD
    A["Audio file<br/>mp3, wav, m4a, webm, opus, flac..."] --> B{"ffmpeg installed?"}
    B -- yes --> C["ffmpeg decodes the file"]
    B -- no --> D["librosa / soundfile decodes the file<br/>(wav, flac, ogg, mp3; m4a/webm may fail)"]
    C -- "decode failed" --> D
    C --> E["Waveform: mono, 22,050 samples per second<br/>(a long list of numbers)"]
    D --> E
    E --> F["Constant-Q transform<br/>(which pitches sound at each moment)"]
    F --> G["BTC transformer<br/>chord probabilities for every frame"]
    G --> H["Smoothing and cleanup<br/>(--smoothing, --min-dur, --level)"]
    E --> I["Beat tracking<br/>tempo and bar lines"]
    H --> J["Chord chart<br/>.chords.txt, .chords.csv, .lab"]
    I --> J
```

1. **Decoding.** Audio files are compressed, and each format packs the sound differently.
   chordchart asks **ffmpeg** to unpack the file into a plain waveform: one channel
   (left and right mixed together), 22,050 samples per second. Each sample is a number
   that says how far the air is pushed at that instant. If ffmpeg is missing or can't read the
   file, chordchart falls back to **librosa**, which handles wav, flac, ogg and mp3 but
   not every format. Install ffmpeg to read m4a and webm files. The file extension is never checked. Whatever
   decodes, works.
2. **From sound to pitches.** The waveform goes through a constant-Q transform,
   processed in 10-second chunks. The result is a picture of which musical pitches are
   sounding over time, with 144 pitch bins at quarter-tone spacing.
3. **Recognizing chords.** The BTC model reads that picture and outputs, for each short
   frame, how likely each chord is.
4. **Cleaning up.** A smoothing step (Viterbi) picks a steady chord sequence instead of
   flickering between guesses. Very short chords are merged away, and labels are
   simplified if you chose `--level beginner`.
5. **Bars and output.** Beat tracking runs on the waveform to estimate tempo and bar lines.
   The chords are then laid out bar by bar and saved.

With `--separate`, Demucs runs before step 2 and removes vocals and drums. The
bass + other stems are decoded the same way and go through steps 2 to 4. The full
mix is still used for beat tracking.

## Accuracy notes

- Expect most chords right on clear pop, rock, folk and worship recordings. Jazz voicings,
  heavy distortion and very fast changes are harder.
- Quick passing chords (like a 2-beat Dsus4 before D) may be smoothed away. Lower
  `--smoothing` and `--min-dur` to catch them.
- 7ths are sometimes reported as plain triads, and vice versa.
- The key and bar lines are estimates. Always check the chart by ear before teaching from it.

## Trying it without a song

`examples/make_test_song.py` synthesizes a 42-second test clip with a known progression:

```bash
python examples/make_test_song.py test_song.wav
python chordchart.py test_song.wav
```

`examples/test_song.mp3` is that clip, ready to try, and `examples/test_song.chords.txt` / `.chords.csv` is the output it should give.

## Autonomous development loop (Claude Code)

The optional `ralph.ps1` runner processes one task at a time from `.ralph/TASKS.md`. It requires Claude Code, Python 3, and a clean Git worktree on a dedicated `ralph/` branch. After Claude completes a task, the runner checks Python compilation, unittest discovery, and CLI help; it commits locally only if those checks pass. It never pushes changes.

For a new checkout that is not yet a Git repository, initialize Git and make a baseline commit first. Then create a dedicated branch and run a bounded number of iterations:

```powershell
git init
git add .
git commit -m "Initial project baseline"
git switch -c ralph/chordchart
.\ralph.ps1 -MaxIterations 3
```

Review the resulting commits before sharing them. Add small, independently testable tasks to `.ralph/TASKS.md`; read [`Agents.md`](Agents.md) and [`.ralph/WORKFLOW.md`](.ralph/WORKFLOW.md) for the agent instructions and safety checks.
See [`Implementation_plan.md`](Implementation_plan.md) for the staged roadmap toward a phone app.

## Credits

- BTC model and weights: Jonggwon Park et al., https://github.com/jayg996/BTC-ISMIR19 (MIT, see `chordlib/btc/LICENSE-BTC`)
- Demucs: Meta AI Research, https://github.com/facebookresearch/demucs (MIT)
- librosa for audio features and beat tracking
