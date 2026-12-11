"""Unit tests for numeric CLI option validation in chordchart.main()."""
import contextlib
import io
import unittest
from unittest import mock

import chordchart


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


if __name__ == "__main__":
    unittest.main()
