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

No admin rights for ffmpeg? Unzip a portable build (for example the "essentials" zip
from gyan.dev) anywhere under `tools/` in this folder: chordchart finds
`tools/**/bin/ffmpeg.exe` on its own. Order of lookup: the `CHORDCHART_FFMPEG`
environment variable (full path to the program), then `ffmpeg` on PATH, then `tools/`.
Without ffmpeg, mp3, wav, flac and ogg still work, but m4a, webm and AAC files don't,
even when they are named `.mp3`, which some YouTube downloaders do.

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

## 3. All settings

Every setting is optional; with none, you get the defaults below. The same settings
are on the web page (see [Web page](#web-page-optional)), except where noted.

```bash
python chordchart.py AUDIO [AUDIO ...] [options]
python chordchart.py --help            # this list, in the terminal
```

### Recognition: what chords are heard

| Option | Values (default) | What it does |
|---|---|---|
| `--engine` | `btc` or `simple` (`btc`) | `btc` is the transformer model: accurate, needs PyTorch. `simple` matches chroma templates: major/minor only, less accurate, no PyTorch. Without PyTorch, `btc` falls back to `simple` and says so |
| `--vocab` | `full` or `majmin` (`full`) | `full` knows 170 chords (7ths, sus, dim, aug...); `majmin` uses the major/minor-only model (simpler, sometimes steadier). BTC only |
| `--level` | `full` or `beginner` (`full`) | `beginner` reduces every chord to a basic triad (G7 to G, Am7 to Am; Dsus4 stays) |
| `--smoothing` | number, 0 or more (`6`) | Higher = fewer, steadier chord changes; lower catches quick changes |
| `--min-dur` | seconds, 0 or more (`0.6`) | Chords shorter than this are merged into their neighbours |
| `--separate` | on/off (off) | Removes vocals and drums with Demucs first. Helps on busy mixes, takes a few minutes. Needs `requirements-separation.txt` (see [Stem separation](#stem-separation-optional)) |
| `--keep-stems DIR` | folder (none) | With `--separate`: also saves the separated stems in `DIR` (handy for practice tracks) |

### Bars and rhythm

| Option | Values (default) | What it does |
|---|---|---|
| `--beats-per-bar` | `0`, or `2` to `12` (`0`) | `0` auto-detects 3/4 vs 4/4; any other number forces it, e.g. `3` for a waltz |
| `--bars-per-line` | whole number, 1 or more (`4`) | Bars on each line of the bar view, the ChordPro file and the lead sheet |
| `--no-bars` | on/off (off) | Skips beat tracking: no tempo, no bar view, just the timeline |

### Key and playing

| Option | Values (default) | What it does |
|---|---|---|
| `--key` | key name (guessed) | Uses this key instead of the guess, e.g. `G`, `Bb`, `F#m`, `Ebm`. Also sets sharp or flat spelling of the chords |
| `--transpose` | `-11` to `11` semitones (`0`) | Shifts the key and every chord name, e.g. `2` turns G into A. Applies to the chart, CSV, ChordPro and lead sheet; `.lab` and `.chords.json` keep the original labels |
| `--capo` | fret `0` to `11` (`0`) | Shows the chord **shapes** to play with a capo on that fret (the key line still shows the sounding key). Combines with `--transpose` |

### Chart and output files

| Option | Values (default) | What it does |
|---|---|---|
| `--numbers` | on/off (off) | Adds a Nashville number view (1, 4, 5, 6m, b7...) relative to the key, below the bar view; on the web page, numbers under each bar |
| `--compact` | on/off (off) | Collapses consecutive identical bar-view lines into one line marked x2, x3... |
| `--json` | on/off (off) | Also writes `<song>.chords.json`: title, engine, length, tempo, beats per bar, key, bar times, simplified and raw segments (untransposed labels) |
| `--chordpro` | on/off (off) | Also writes `<song>.cho` in ChordPro format: title, key, tempo and capo directives, one line of `[chords]` per bar-view row |
| `--out-dir DIR` | folder (next to the audio) | Where to save the results. CLI only: the web page offers downloads instead |

Files written for each song:

| File | When | Contents |
|---|---|---|
| `<song>.chords.txt` | always | The chart: header, bar view, number view (`--numbers`), simplified timeline |
| `<song>.chords.csv` | always | Simplified timeline for a spreadsheet: start, end, chord, chord as played (capo shape) |
| `<song>.lab` | always | Raw, unsimplified chord timings (standard .lab format, opens in Sonic Visualiser) |
| `<song>.chords.json` | `--json` | The analysis as data, for other programs |
| `<song>.cho` | `--chordpro` | ChordPro song sheet, for apps like OnSong or SongbookPro |

### Examples

```bash
python chordchart.py song.mp3 --capo 2 --level beginner        # easy shapes for a capo on 2
python chordchart.py song.mp3 --key Bb --numbers               # set the key, add Nashville numbers
python chordchart.py song.mp3 --transpose -2 --compact         # down a tone, shorter chart
python chordchart.py waltz.wav --beats-per-bar 3 --bars-per-line 6
python chordchart.py song.mp3 --json --chordpro --out-dir charts/
python chordchart.py songs/*.mp3 --out-dir charts/              # several files at once
```

The command exits with status 0 when every file was charted, and 1 when a file was
missing or could not be decoded (the other files are still charted).

## Web page (optional)

Prefer clicking to typing? Start the local web page:

```bash
python -m chordlib.web
```

Then open <http://127.0.0.1:8000/> in your browser, pick an audio file and click
**Make chart**. The lead sheet (bar grid with key, tempo and chords used) appears on the
page, with download buttons for the lead sheet (`.leadsheet.html`), the chart
(`.chords.txt`), `.chords.csv` and `.lab`, plus `.chords.json` and `.cho` when those
settings are on. If the file can't be analysed, the error is shown on the page instead.

The page has two panes: **Settings** on the left, and the upload button and the chords
in the centre (on a narrow window the settings move below). The settings pane has every option from [All settings](#3-all-settings)
except `--out-dir`, grouped as on this page, with the same defaults and limits. The page
remembers your changes in this browser, shows how many differ from the defaults, and
**Reset to defaults** clears them. The theme picker at the top switches between the five
Clement themes (Calm by default) and light, dark or automatic mode; the lead sheet
follows it, and prints in black on white.

Server options:

| Option | Values (default) | What it does |
|---|---|---|
| `--port` | port number (`$PORT` if set, else `8000`) | Port to listen on, e.g. `--port 8080` if 8000 is taken |
| `--engine` | `btc` or `simple` (`btc`) | The engine preselected on the page, e.g. `simple` without PyTorch |
| `--host` | address (`127.0.0.1`) | Address to listen on; anything else needs `--public` |
| `--public` | on/off (off) | For [hosting the page](#hosting-the-web-page-online) on the internet |
| `--max-mb` | MB (`100`) | Largest upload accepted |
| `--max-jobs` | number (`1`) | With `--public`: charts made at once; more uploads get "busy, try again" |

For scripts: `POST /chart` takes the audio file as the raw request body, its name in an
`X-File-Name` header (URL-encoded), and the settings as query parameters named like the
options without the dashes (`/chart?capo=2&numbers=1&beats_per_bar=3`; on/off settings
take `1` or `0`). It answers with the lead sheet HTML, or with JSON
(`{"sheet", "files": [{"name", "text"}], "notes"}`) when you add `format=bundle`. An
invalid setting gets a 400 with the same message as the CLI.

By default the server listens on 127.0.0.1 only, so other computers can't reach it, and it uses
only the Python standard library on top of the normal setup; the page and its theme
load nothing from the internet. Files up to 100 MB are accepted. Each upload is saved
to a temporary file for the analysis and deleted right after. It handles one upload at
a time. Press Ctrl+C in the terminal to stop the server.

## Hosting the web page online

To let other people use chordchart from a link, run the web page on a hosting service.
The repo has a `Dockerfile` for that. It installs ffmpeg and CPU-only PyTorch, includes
the bundled model weights, and starts:

```bash
python -m chordlib.web --public --host 0.0.0.0 --port $PORT --max-mb 50 --max-jobs 1
```

`--public` makes the page safe to put on the internet:

- The **Remove vocals and drums** and **Save the separated stems** settings are removed
  from the page, and the server rejects them. Stems would be written to the server's
  disk, and Demucs is too slow and heavy for a shared server.
- Only `--max-jobs` charts are made at once. Other uploads get a "server is busy" message
  (HTTP 503) instead of piling up.
- Idle or stalled connections are dropped after 60 seconds.
- The page tells visitors that their file is uploaded, analysed and deleted right after.

Without `--public` the server refuses any address but 127.0.0.1.

Try the image on your own computer first (needs [Docker](https://www.docker.com/)):

```bash
docker build -t chordchart .
docker run --rm -p 7860:7860 chordchart
```

Then open <http://127.0.0.1:7860/>. Set `-e MAX_MB=30` or `-e MAX_JOBS=2` on
`docker run` (or as variables on the host) to change the limits.

### Hosting on Google Cloud Run

[Cloud Run](https://cloud.google.com/run) builds the `Dockerfile` in Google Cloud and runs
it only while someone is using it, so an idle page costs nothing. Its monthly free
allowance covers light use. Docker isn't needed on your computer.

One-time setup:

1. Sign in at <https://console.cloud.google.com/> with a Google account, create a
   project (for example `chordchart`), and note its **project ID**.
2. Turn on billing for the project (**Billing** in the console menu). Cloud Run needs a
   billing account even when you stay within the free allowance. It's a good idea to add
   a small budget alert under **Billing → Budgets & alerts**.
3. Install the Google Cloud CLI (`gcloud`), for example with
   `winget install Google.CloudSDK`, then open a new terminal and sign in with
   `gcloud auth login`.

Deploy, and redeploy after every change, from the project folder:

```powershell
.\deploy-cloudrun.ps1 -Project <your-project-id>
```

The first deploy takes about 10 minutes while Cloud Build installs PyTorch. It ends by
printing the app's address, which looks like `https://chordchart-<numbers>.<region>.run.app`.
`.gcloudignore` keeps the upload to what the image needs.

The script sets these Cloud Run limits:

| Setting | Value | Why |
|---|---|---|
| Memory / CPU | 2 GiB / 2 CPUs | PyTorch and the BTC model need about 2 GB |
| `MAX_MB` | 30 | Cloud Run refuses requests over 32 MiB |
| Timeout | 600 s | A long song can take a few minutes on a cold start |
| Instances | 0 to 2 | Nothing runs while idle; at most two run at once, which caps the bill |
| Concurrency / `MAX_JOBS` | 4 / 1 | Each instance makes one chart at a time; a second upload is told to try again |

The first visit after a quiet spell waits a few seconds while an instance starts. You
pay only for time spent serving requests, and past the free allowance only for what you
use. Cloud Build also stores the image in Artifact Registry, which can cost a few cents a
month once it passes the free storage.

### Other hosts

Any service that runs a Dockerfile works the same way: Hugging Face Spaces (Docker
Spaces need its PRO plan since mid-2026), Render, Railway or Fly.io. They set `$PORT`
themselves. Give the service at least 2 GB of memory for PyTorch; free plans with
512 MB are too small.

### GitHub Pages front page

`docs/` holds a static front page for chordchart: what it does, an example lead sheet
(`docs/sample-leadsheet.html`, made from the synthetic `examples/test_song.mp3`), how
it works, and how to run it yourself. GitHub Pages can't run chordchart itself, so the
page links to the hosted app. It can also load the app inside the page when a visitor
asks, so plain visits don't start a server.

1. Near the top of `docs/index.html`, set `APP_URL` to the hosted app (the address
   `deploy-cloudrun.ps1` prints) and `REPO_URL` to the GitHub repo. Left empty, the
   page says the hosted version is coming soon and hides the **Try it here** section.
2. Push the repo to GitHub. On GitHub, open **Settings → Pages**, set **Source** to
   **Deploy from a branch**, then pick `main` and `/docs`, and save.
3. A minute later the page is at `https://<you>.github.io/chordchart/`.

To preview it locally: `python -m http.server 8090 --directory docs`, then open
<http://127.0.0.1:8090/>.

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

Runner settings: `-MaxIterations` (1 to 20, default 1) is how many tasks to do in one run;
`-MaxTurns` (1 to 100, default 30) caps the Claude turns per task.

Review the resulting commits before sharing them. Add small, independently testable tasks to `.ralph/TASKS.md`; read [`Agents.md`](Agents.md) and [`.ralph/WORKFLOW.md`](.ralph/WORKFLOW.md) for the agent instructions and safety checks.
See [`Implementation_plan.md`](Implementation_plan.md) for the staged roadmap toward a phone app.

## Credits

- BTC model and weights: Jonggwon Park et al., https://github.com/jayg996/BTC-ISMIR19 (MIT, see `chordlib/btc/LICENSE-BTC`)
- Demucs: Meta AI Research, https://github.com/facebookresearch/demucs (MIT)
- librosa for audio features and beat tracking
