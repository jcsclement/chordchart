"""Unit tests for chordchart.main(): option validation and exit status."""
import contextlib
import io
import os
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
        with mock.patch.object(audio.shutil, "which", return_value=None), \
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
        with mock.patch.object(audio.shutil, "which", return_value="ffmpeg"), \
                mock.patch.object(audio.subprocess, "run", return_value=ffmpeg_result), \
                mock.patch.dict(sys.modules, {"librosa": fake_librosa}), \
                contextlib.redirect_stderr(err):
            with self.assertRaises(AudioDecodeError) as ctx:
                audio.load_audio("bad.mp3")
        self.assertIn("EOFError", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
