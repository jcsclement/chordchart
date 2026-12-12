"""Unit tests for chordchart.main(): option validation and exit status."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import chordchart
from chordlib import analysis, audio
from chordlib.audio import AudioDecodeError


def run_main(*extra):
    """Run main() on a fake audio path; the file check and process() are mocked.

    Returns (exit_code, stderr_text, process_mock). exit_code is None when
    argparse accepted the arguments.
    """
    err = io.StringIO()
    with mock.patch.object(chordchart, "process") as proc, \
            mock.patch.object(chordchart.os.path, "isfile", return_value=True), \
            contextlib.redirect_stderr(err):
        try:
            chordchart.main(["song.wav", *extra])
            code = None
        except SystemExit as exc:
            code = exc.code
    return code, err.getvalue(), proc


class InvalidNumericOptionTests(unittest.TestCase):
    CASES = [
        (["--capo", "-1"], "argument --capo: must be between 0 and 11"),
        (["--capo", "12"], "argument --capo: must be between 0 and 11"),
        (["--capo", "two"], "argument --capo: invalid integer value"),
        (["--min-dur", "-0.1"], "argument --min-dur: must be at least 0"),
        (["--min-dur", "nan"], "argument --min-dur: must be a finite number"),
        (["--min-dur", "abc"], "argument --min-dur: invalid number"),
        (["--smoothing", "-1"], "argument --smoothing: must be at least 0"),
        (["--smoothing", "inf"], "argument --smoothing: must be a finite number"),
        (["--bars-per-line", "0"], "argument --bars-per-line: must be at least 1"),
        (["--bars-per-line", "-3"], "argument --bars-per-line: must be at least 1"),
        (["--beats-per-bar", "1"], "argument --beats-per-bar: must be 0 (auto-detect) or between 2 and 12"),
        (["--beats-per-bar", "13"], "argument --beats-per-bar: must be 0 (auto-detect) or between 2 and 12"),
        (["--beats-per-bar", "-1"], "argument --beats-per-bar: must be 0 (auto-detect) or between 2 and 12"),
        (["--beats-per-bar", "3.5"], "argument --beats-per-bar: invalid integer value"),
    ]

    def test_invalid_values_exit_with_argparse_error(self):
        for argv, message in self.CASES:
            with self.subTest(argv=argv):
                code, err, proc = run_main(*argv)
                self.assertEqual(code, 2)
                self.assertIn("error: " + message, err)
                proc.assert_not_called()


class ValidNumericOptionTests(unittest.TestCase):
    def test_defaults_unchanged(self):
        code, _, proc = run_main()
        self.assertIsNone(code)
        args = proc.call_args[0][1]
        self.assertEqual(args.capo, 0)
        self.assertEqual(args.min_dur, 0.6)
        self.assertEqual(args.smoothing, 6.0)
        self.assertEqual(args.beats_per_bar, 0)
        self.assertEqual(args.bars_per_line, 4)

    def test_boundary_values_accepted(self):
        for argv, attr, expected in [
            (["--capo", "0"], "capo", 0),
            (["--capo", "11"], "capo", 11),
            (["--min-dur", "0"], "min_dur", 0.0),
            (["--smoothing", "0"], "smoothing", 0.0),
            (["--smoothing", "12.5"], "smoothing", 12.5),
            (["--bars-per-line", "1"], "bars_per_line", 1),
            (["--beats-per-bar", "0"], "beats_per_bar", 0),
            (["--beats-per-bar", "2"], "beats_per_bar", 2),
            (["--beats-per-bar", "12"], "beats_per_bar", 12),
        ]:
            with self.subTest(argv=argv):
                code, _, proc = run_main(*argv)
                self.assertIsNone(code)
                proc.assert_called_once()
                value = getattr(proc.call_args[0][1], attr)
                self.assertEqual(value, expected)
                self.assertIs(type(value), type(expected))


class KeyOptionTests(unittest.TestCase):
    def test_default_is_no_key(self):
        code, _, proc = run_main()
        self.assertIsNone(code)
        self.assertIsNone(proc.call_args[0][1].key)

    def test_valid_keys_accepted(self):
        for key in ["Bb", "F#m", "C", "Am", "eb"]:
            with self.subTest(key=key):
                code, _, proc = run_main("--key", key)
                self.assertIsNone(code)
                self.assertEqual(proc.call_args[0][1].key, key)

    def test_invalid_keys_exit_with_argparse_error(self):
        for key in ["H", "Cb", "Bbb", "G7", ""]:
            with self.subTest(key=key):
                code, err, proc = run_main("--key", key)
                self.assertEqual(code, 2)
                self.assertIn("error: argument --key: invalid key %r" % key, err)
                proc.assert_not_called()


class TransposeOptionTests(unittest.TestCase):
    def test_default_is_zero(self):
        code, _, proc = run_main()
        self.assertIsNone(code)
        self.assertEqual(proc.call_args[0][1].transpose, 0)

    def test_boundary_values_accepted(self):
        for value in ["-11", "-1", "0", "5", "11"]:
            with self.subTest(value=value):
                code, _, proc = run_main("--transpose", value)
                self.assertIsNone(code)
                self.assertEqual(proc.call_args[0][1].transpose, int(value))

    def test_invalid_values_exit_with_argparse_error(self):
        for value, message in [("12", "must be between -11 and 11"),
                               ("-12", "must be between -11 and 11"),
                               ("two", "invalid integer value"),
                               ("1.5", "invalid integer value")]:
            with self.subTest(value=value):
                code, err, proc = run_main("--transpose", value)
                self.assertEqual(code, 2)
                self.assertIn("error: argument --transpose: " + message, err)
                proc.assert_not_called()


class TransposeOutputTests(unittest.TestCase):
    SEGS = [[0.0, 2.0, "C"], [2.0, 4.0, "G:7"], [4.0, 6.0, "A:min"], [6.0, 8.0, "N"]]

    def run_process(self, key="C", key_set=False, key_flats=None, **opts):
        result = analysis.AnalysisResult(
            title="song.wav", engine="e", length=8.0, tempo=None, beats_per_bar=4,
            key=key, bars=[], segments=[list(s) for s in self.SEGS],
            raw_segments=[list(s) for s in self.SEGS], key_set=key_set, key_flats=key_flats)
        args = dict(engine="simple", vocab="full", level="full", separate=False,
                    keep_stems=None, capo=0, key=None, transpose=0, min_dur=0.6,
                    smoothing=6.0, beats_per_bar=0, bars_per_line=4, no_bars=True)
        args.update(opts)
        with tempfile.TemporaryDirectory() as tmp:
            args["out_dir"] = tmp
            out = io.StringIO()
            with mock.patch.object(chordchart, "analyze", return_value=result), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                chordchart.process("song.wav", chordchart.argparse.Namespace(**args))
            files = {}
            for name in ("song.chords.txt", "song.chords.csv", "song.lab"):
                with open(os.path.join(tmp, name), encoding="utf-8") as f:
                    files[name] = f.read()
        self.assertEqual(result.segments, self.SEGS)  # result is not modified
        return out.getvalue(), files

    def test_default_output_unchanged(self):
        out, files = self.run_process()
        self.assertNotIn("Transposed", out)
        self.assertIn("Key (guess) : C", out)
        self.assertIn("Chords used : C  G7  Am", out)
        self.assertEqual(files["song.chords.csv"].splitlines()[1:],
                         ["0.00,2.00,C,C", "2.00,4.00,G7,G7", "4.00,6.00,Am,Am",
                          "6.00,8.00,N.C.,N.C."])

    def test_transpose_shifts_chart_and_csv_but_not_lab(self):
        out, files = self.run_process(transpose=2)
        lines = out.splitlines()
        self.assertIn("Key (guess) : D", lines)
        self.assertIn("Transposed  : +2 semitones (chords and key below are shifted)", lines)
        self.assertIn("Chords used : D  A7  Bm", lines)
        self.assertEqual(out, files["song.chords.txt"] + "\n")
        self.assertEqual(files["song.chords.csv"].splitlines()[1:],
                         ["0.00,2.00,D,D", "2.00,4.00,A7,A7", "4.00,6.00,Bm,Bm",
                          "6.00,8.00,N.C.,N.C."])
        self.assertEqual(files["song.lab"],
                         "0.000 2.000 C\n2.000 4.000 G:7\n4.000 6.000 A:min\n6.000 8.000 N\n")

    def test_negative_transpose_to_flat_key_uses_flats(self):
        out, _ = self.run_process(transpose=-2)
        self.assertIn("Key (guess) : Bb", out)
        self.assertIn("Chords used : Bb  F7  Gm", out)

    def test_transpose_with_capo(self):
        out, files = self.run_process(transpose=2, capo=2)
        lines = out.splitlines()
        self.assertIn("Key (guess) : D", lines)
        self.assertIn("Capo        : 2  (chord names below are the SHAPES to play, in C)", lines)
        self.assertIn("Chords used : C  G7  Am", lines)
        self.assertEqual(files["song.chords.csv"].splitlines()[1:3],
                         ["0.00,2.00,D,C", "2.00,4.00,A7,G7"])
        self.assertIn("0.000 2.000 C\n", files["song.lab"])

    def test_transpose_with_set_key(self):
        out, _ = self.run_process(key="A#", key_set=True, key_flats=True, transpose=1)
        self.assertIn("Key (set)   : B", out)
        self.assertIn("Transposed  : +1 semitones", out)


class NumbersOptionTests(unittest.TestCase):
    SEGS = [[0.0, 2.0, "C"], [2.0, 4.0, "G:7"], [4.0, 6.0, "A:min"], [6.0, 8.0, "A#"]]
    BARS = [0.0, 2.0, 4.0, 6.0, 8.0]

    def run_process(self, **opts):
        result = analysis.AnalysisResult(
            title="song.wav", engine="e", length=8.0, tempo=120.0, beats_per_bar=4,
            key="C", bars=list(self.BARS), segments=[list(s) for s in self.SEGS],
            raw_segments=[list(s) for s in self.SEGS])
        args = dict(engine="simple", vocab="full", level="full", separate=False,
                    keep_stems=None, capo=0, key=None, transpose=0, min_dur=0.6,
                    smoothing=6.0, beats_per_bar=0, bars_per_line=4, no_bars=False,
                    numbers=False)
        args.update(opts)
        with tempfile.TemporaryDirectory() as tmp:
            args["out_dir"] = tmp
            out = io.StringIO()
            with mock.patch.object(chordchart, "analyze", return_value=result), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                chordchart.process("song.wav", chordchart.argparse.Namespace(**args))
            with open(os.path.join(tmp, "song.chords.txt"), encoding="utf-8") as f:
                txt = f.read()
        self.assertEqual(out.getvalue(), txt + "\n")
        return txt.splitlines()

    def test_default_output_has_no_number_view(self):
        lines = self.run_process()
        self.assertIn("0:00.0  bar   1  | C       | G7      | Am      | A#      |", lines)
        self.assertFalse(any("NUMBER VIEW" in line for line in lines))

    def test_numbers_print_below_the_bar_view(self):
        lines = self.run_process(numbers=True)
        i = lines.index("NUMBER VIEW  (Nashville numbers, 1 = C)")
        self.assertGreater(i, lines.index(
            "0:00.0  bar   1  | C       | G7      | Am      | A#      |"))
        self.assertEqual(lines[i + 2], "0:00.0  bar   1  | 1       | 5(7)    | 6m      | b7      |")

    def test_numbers_with_transpose_and_capo_stay_relative(self):
        lines = self.run_process(numbers=True, transpose=2, capo=2)
        self.assertIn("NUMBER VIEW  (Nashville numbers, 1 = D)", lines)
        self.assertIn("0:00.0  bar   1  | 1       | 5(7)    | 6m      | b7      |", lines)

    def test_flag_defaults_off(self):
        code, _, proc = run_main()
        self.assertIsNone(code)
        self.assertFalse(proc.call_args[0][1].numbers)
        code, _, proc = run_main("--numbers")
        self.assertIsNone(code)
        self.assertTrue(proc.call_args[0][1].numbers)


class CompactOptionTests(unittest.TestCase):
    # C G | C G repeated, then Am
    SEGS = [[0.0, 2.0, "C"], [2.0, 4.0, "G"], [4.0, 6.0, "C"], [6.0, 8.0, "G"],
            [8.0, 10.0, "A:min"]]
    BARS = [0.0, 2.0, 4.0, 6.0, 8.0, 10.0]

    def run_process(self, **opts):
        opts.setdefault("bars_per_line", 2)
        return NumbersOptionTests.run_process(self, **opts)

    def test_default_output_keeps_every_line(self):
        lines = self.run_process()
        self.assertIn("0:00.0  bar   1  | C       | G       |", lines)
        self.assertIn("0:04.0  bar   3  | C       | G       |", lines)

    def test_compact_collapses_repeated_lines(self):
        lines = self.run_process(compact=True)
        self.assertIn("0:00.0  bar   1  | C       | G       |  x2", lines)
        self.assertIn("0:08.0  bar   5  | Am      |", lines)
        self.assertFalse(any("bar   3" in line for line in lines))

    def test_flag_defaults_off(self):
        code, _, proc = run_main()
        self.assertIsNone(code)
        self.assertFalse(proc.call_args[0][1].compact)
        code, _, proc = run_main("--compact")
        self.assertIsNone(code)
        self.assertTrue(proc.call_args[0][1].compact)


class JsonOptionTests(unittest.TestCase):
    SEGS = [[0.0, 2.0, "C"], [2.0, 4.0, "G:7"], [4.0, 6.0, "A:min"], [6.0, 8.0, "N"]]
    RAW = [[0.0, 0.2, "F"], [0.2, 2.0, "C"], [2.0, 4.0, "G:7"], [4.0, 6.0, "A:min"],
           [6.0, 8.0, "N"]]

    def run_process(self, **opts):
        result = analysis.AnalysisResult(
            title="song.wav", engine="e", length=8.0, tempo=96.0, beats_per_bar=4,
            key="C", bars=[0.0, 2.0, 4.0, 6.0], segments=[list(s) for s in self.SEGS],
            raw_segments=[list(s) for s in self.RAW])
        args = dict(engine="simple", vocab="full", level="full", separate=False,
                    keep_stems=None, capo=0, key=None, transpose=0, min_dur=0.6,
                    smoothing=6.0, beats_per_bar=0, bars_per_line=4, no_bars=False)
        args.update(opts)
        with tempfile.TemporaryDirectory() as tmp:
            args["out_dir"] = tmp
            out, err = io.StringIO(), io.StringIO()
            with mock.patch.object(chordchart, "analyze", return_value=result), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                chordchart.process("song.wav", chordchart.argparse.Namespace(**args))
            files = {}
            for name in sorted(os.listdir(tmp)):
                with open(os.path.join(tmp, name), encoding="utf-8") as f:
                    files[name] = f.read()
        return out.getvalue(), err.getvalue(), files

    def test_default_writes_no_json(self):
        out, err, files = self.run_process()
        self.assertEqual(sorted(files), ["song.chords.csv", "song.chords.txt", "song.lab"])
        self.assertIn(".chords.txt / .chords.csv / .lab  (", err)
        self.assertNotIn(".chords.json", err)

    def test_json_writes_file_and_keeps_other_outputs(self):
        base_out, _, base_files = self.run_process()
        out, err, files = self.run_process(json=True)
        self.assertEqual(out, base_out)
        for name, text in base_files.items():
            self.assertEqual(files[name], text)
        self.assertIn(".chords.txt / .chords.csv / .lab / .chords.json  (", err)
        data = json.loads(files["song.chords.json"])
        self.assertEqual(data["title"], "song.wav")
        self.assertEqual(data["engine"], "e")
        self.assertEqual(data["length"], 8.0)
        self.assertEqual(data["tempo"], 96.0)
        self.assertEqual(data["beats_per_bar"], 4)
        self.assertEqual(data["key"], "C")
        self.assertEqual(data["bars"], [0.0, 2.0, 4.0, 6.0])
        self.assertEqual(data["segments"],
                         [{"start": s, "end": e, "chord": c} for s, e, c in self.SEGS])
        self.assertEqual(data["raw_segments"],
                         [{"start": s, "end": e, "chord": c} for s, e, c in self.RAW])

    def test_json_is_untransposed(self):
        _, _, files = self.run_process(json=True, transpose=2, capo=3)
        data = json.loads(files["song.chords.json"])
        self.assertEqual(data["key"], "C")
        self.assertEqual(data["segments"][1]["chord"], "G:7")

    def test_flag_defaults_off(self):
        code, _, proc = run_main()
        self.assertIsNone(code)
        self.assertFalse(proc.call_args[0][1].json)
        code, _, proc = run_main("--json")
        self.assertIsNone(code)
        self.assertTrue(proc.call_args[0][1].json)


class ChordProOptionTests(unittest.TestCase):
    SEGS, RAW = JsonOptionTests.SEGS, JsonOptionTests.RAW

    def run_process(self, **opts):
        return JsonOptionTests.run_process(self, **opts)

    def test_default_writes_no_chordpro(self):
        _, err, files = self.run_process()
        self.assertNotIn("song.cho", files)
        self.assertIn(".chords.txt / .chords.csv / .lab  (", err)
        self.assertNotIn(".lab / .cho", err)

    def test_chordpro_writes_file_and_keeps_other_outputs(self):
        base_out, _, base_files = self.run_process()
        out, err, files = self.run_process(chordpro=True)
        self.assertEqual(out, base_out)
        for name, text in base_files.items():
            self.assertEqual(files[name], text)
        self.assertIn(".chords.txt / .chords.csv / .lab / .cho  (", err)
        self.assertEqual(files["song.cho"],
                         "{title: song}\n{key: C}\n{tempo: 96}\n\n| [C] | [G7] | [Am] |\n")

    def test_chordpro_with_capo_and_transpose(self):
        _, _, files = self.run_process(chordpro=True, transpose=2, capo=2, bars_per_line=2)
        self.assertEqual(files["song.cho"].splitlines(),
                         ["{title: song}", "{key: D}", "{tempo: 96}", "{capo: 2}", "",
                          "| [C] | [G7] |", "| [Am] |"])

    def test_flag_defaults_off(self):
        code, _, proc = run_main()
        self.assertIsNone(code)
        self.assertFalse(proc.call_args[0][1].chordpro)
        code, _, proc = run_main("--chordpro")
        self.assertIsNone(code)
        self.assertTrue(proc.call_args[0][1].chordpro)


class ExitStatusTests(unittest.TestCase):
    """main() returns 1 when any file is missing or undecodable, 0 otherwise,
    and always goes on to process the remaining files."""

    def run_files(self, paths, existing, process_side_effect=None):
        err = io.StringIO()
        with mock.patch.object(chordchart, "process",
                               side_effect=process_side_effect) as proc, \
                mock.patch.object(chordchart.os.path, "isfile",
                                  side_effect=lambda p: p in existing), \
                contextlib.redirect_stderr(err):
            code = chordchart.main(list(paths))
        processed = [c[0][0] for c in proc.call_args_list]
        return code, err.getvalue(), processed

    def test_all_files_ok_returns_zero(self):
        code, err, processed = self.run_files(["a.wav", "b.wav"], {"a.wav", "b.wav"})
        self.assertEqual(code, 0)
        self.assertEqual(processed, ["a.wav", "b.wav"])
        self.assertEqual(err, "")

    def test_missing_file_returns_one_and_continues(self):
        code, err, processed = self.run_files(
            ["missing.wav", "b.wav", "gone.mp3"], {"b.wav"})
        self.assertEqual(code, 1)
        self.assertEqual(processed, ["b.wav"])
        self.assertIn("File not found: missing.wav", err)
        self.assertIn("File not found: gone.mp3", err)

    def test_decode_failure_returns_one_and_continues(self):
        def fake_process(path, args):
            if path == "bad.wav":
                raise AudioDecodeError("could not decode bad.wav: corrupt header")

        code, err, processed = self.run_files(
            ["bad.wav", "good.wav"], {"bad.wav", "good.wav"}, fake_process)
        self.assertEqual(code, 1)
        self.assertEqual(processed, ["bad.wav", "good.wav"])
        self.assertIn("Error: could not decode bad.wav: corrupt header", err)

    def test_other_errors_still_propagate(self):
        def boom(path, args):
            raise RuntimeError("unexpected")

        with self.assertRaises(RuntimeError):
            self.run_files(["a.wav"], {"a.wav"}, boom)

    def test_decode_failure_from_audio_loading_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "bad.wav")
            with open(src, "wb") as f:
                f.write(b"not audio")
            out_dir = os.path.join(tmp, "out")
            err, out = io.StringIO(), io.StringIO()
            with mock.patch.object(analysis, "load_audio",
                                   side_effect=AudioDecodeError("could not decode bad.wav: x")), \
                    contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
                code = chordchart.main([src, "--out-dir", out_dir])
            self.assertEqual(code, 1)
            self.assertIn("Error: could not decode bad.wav", err.getvalue())
            self.assertEqual(out.getvalue(), "")
            self.assertFalse(os.path.exists(out_dir))

    def test_script_exit_status_for_missing_file(self):
        script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                              "chordchart.py")
        res = subprocess.run([sys.executable, script, "definitely_missing_file.wav"],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(res.returncode, 1)
        self.assertIn(b"File not found: definitely_missing_file.wav", res.stderr)


class LoadAudioDecodeErrorTests(unittest.TestCase):
    def test_librosa_failure_raises_audio_decode_error(self):
        fake_librosa = mock.Mock()
        fake_librosa.load.side_effect = ValueError("bad data")
        with mock.patch.object(audio, "find_ffmpeg", return_value=None), \
                mock.patch.dict(sys.modules, {"librosa": fake_librosa}):
            with self.assertRaises(AudioDecodeError) as ctx:
                audio.load_audio("bad.wav")
        self.assertIn("bad.wav", str(ctx.exception))
        self.assertIn("bad data", str(ctx.exception))

    def test_ffmpeg_and_librosa_failure_raises_audio_decode_error(self):
        fake_librosa = mock.Mock()
        fake_librosa.load.side_effect = EOFError()
        ffmpeg_result = mock.Mock(returncode=1, stdout=b"", stderr=b"Invalid data")
        err = io.StringIO()
        with mock.patch.object(audio, "find_ffmpeg", return_value="ffmpeg"), \
                mock.patch.object(audio.subprocess, "run", return_value=ffmpeg_result), \
                mock.patch.dict(sys.modules, {"librosa": fake_librosa}), \
                contextlib.redirect_stderr(err):
            with self.assertRaises(AudioDecodeError) as ctx:
                audio.load_audio("bad.mp3")
        self.assertIn("EOFError", str(ctx.exception))


class FindFfmpegTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"

    def make(self, *parts):
        path = os.path.join(self.tmp, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "wb").close()
        return path

    def find(self, which=None, env=None):
        environ = {k: v for k, v in os.environ.items() if k != "CHORDCHART_FFMPEG"}
        if env:
            environ["CHORDCHART_FFMPEG"] = env
        with mock.patch.object(audio, "TOOLS_DIR", self.tmp), \
                mock.patch.object(audio.shutil, "which", return_value=which), \
                mock.patch.dict(os.environ, environ, clear=True):
            return audio.find_ffmpeg()

    def test_unpacked_build_under_tools_is_found(self):
        path = self.make("ffmpeg-9.1-essentials_build", "ffmpeg-9.1-essentials_build", "bin", self.exe)
        self.assertEqual(self.find(), path)

    def test_path_wins_over_tools(self):
        self.make("build", "bin", self.exe)
        self.assertEqual(self.find(which="C:/ffmpeg/bin/ffmpeg.exe"), "C:/ffmpeg/bin/ffmpeg.exe")

    def test_environment_variable_wins(self):
        self.make("build", "bin", self.exe)
        chosen = self.make("elsewhere", self.exe)
        self.assertEqual(self.find(which="C:/ffmpeg/bin/ffmpeg.exe", env=chosen), chosen)

    def test_missing_environment_path_is_ignored(self):
        self.assertIsNone(self.find(env=os.path.join(self.tmp, "nope", self.exe)))

    def test_none_when_nowhere(self):
        self.assertIsNone(self.find())

    def test_load_audio_runs_the_found_ffmpeg(self):
        result = mock.Mock(returncode=0, stdout=b"\x00" * 8, stderr=b"")
        with mock.patch.object(audio, "find_ffmpeg", return_value="X:/tools/ffmpeg.exe"), \
                mock.patch.object(audio.subprocess, "run", return_value=result) as run:
            y, sr = audio.load_audio("song.m4a")
        self.assertEqual(run.call_args[0][0][0], "X:/tools/ffmpeg.exe")
        self.assertEqual((len(y), sr), (2, audio.SR))


if __name__ == "__main__":
    unittest.main()
