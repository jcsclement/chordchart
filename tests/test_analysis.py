"""Unit tests for chordlib.analysis.analyze() and its use by the CLI.

Audio loading, the recognition engines and beat tracking are mocked with
synthetic data, so no audio, model weights or PyTorch are needed.
"""
import argparse
import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

import numpy as np

import chordchart
from chordlib import analysis, chart, engines

SR = 100
LENGTH = 8.0
FRAME_SEC = 0.5
LABELS = ["C", "G", "A:min", "F"]
# 2 s per chord: C, G, A:min, F (4 frames each at 0.5 s per frame)
SEQUENCE = [0] * 4 + [1] * 4 + [2] * 4 + [3] * 4


def fake_probs():
    probs = np.full((len(SEQUENCE), len(LABELS)), 0.01)
    for t, k in enumerate(SEQUENCE):
        probs[t, k] = 0.97
    return probs


def fake_audio(*_args, **_kwargs):
    return np.zeros(int(LENGTH * SR)), SR


def fake_recognize(*_args, **_kwargs):
    return fake_probs(), FRAME_SEC, list(LABELS)


def make_args(**overrides):
    values = dict(engine="simple", vocab="full", level="full", separate=False,
                  keep_stems=None, capo=0, min_dur=0.6, smoothing=6.0,
                  beats_per_bar=0, bars_per_line=4, no_bars=True, out_dir=None)
    values.update(overrides)
    return argparse.Namespace(**values)


BEATS = np.arange(0.0, LENGTH, 0.5)  # 120 BPM


class AnalyzeTests(unittest.TestCase):
    def run_analyze(self, args, torch=False, path="music/song.wav"):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(analysis, "load_audio", side_effect=fake_audio) as load, \
                mock.patch.object(analysis, "separate_harmonic_stems",
                                  side_effect=fake_audio) as sep, \
                mock.patch.object(analysis, "torch_available", return_value=torch), \
                mock.patch.object(engines, "simple_recognize",
                                  side_effect=fake_recognize) as simple, \
                mock.patch.object(engines, "btc_recognize",
                                  side_effect=fake_recognize) as btc, \
                mock.patch.object(analysis, "detect_beats",
                                  return_value=(120.0, BEATS)) as beats, \
                mock.patch("builtins.open", side_effect=AssertionError("no file writes")), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            result = analysis.analyze(path, args)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(err.getvalue(), "")
        self.mocks = dict(load=load, sep=sep, simple=simple, btc=btc, beats=beats)
        return result

    def test_simple_engine_without_bars(self):
        r = self.run_analyze(make_args())
        self.assertIsInstance(r, analysis.AnalysisResult)
        self.assertEqual(r.title, "song.wav")
        self.assertEqual(r.engine, "simple chroma templates (major/minor)")
        self.assertEqual(r.length, LENGTH)
        self.assertIsNone(r.tempo)
        self.assertEqual(r.beats_per_bar, 4)
        self.assertEqual(r.meter_src, "auto-detected")
        self.assertEqual(r.bars, [])
        self.assertEqual(r.key, "C")
        expected = [[0.0, 2.0, "C"], [2.0, 4.0, "G"], [4.0, 6.0, "A:min"], [6.0, 8.0, "F"]]
        self.assertEqual([list(s) for s in r.raw_segments], expected)
        self.assertEqual([list(s) for s in r.segments], expected)
        self.assertEqual(r.notes, [])
        self.mocks["load"].assert_called_once_with("music/song.wav")
        self.mocks["simple"].assert_called_once()
        self.mocks["btc"].assert_not_called()
        self.mocks["beats"].assert_not_called()

    def test_guessed_key_by_default(self):
        r = self.run_analyze(make_args(key=None))
        self.assertEqual(r.key, "C")
        self.assertFalse(r.key_set)
        self.assertIsNone(r.key_flats)

    def test_key_option_overrides_guess(self):
        r = self.run_analyze(make_args(key="Bb"))
        self.assertEqual(r.key, "A#")
        self.assertTrue(r.key_set)
        self.assertTrue(r.key_flats)
        r = self.run_analyze(make_args(key="F#m"))
        self.assertEqual(r.key, "F#:min")
        self.assertFalse(r.key_flats)

    def test_btc_engine_vocab(self):
        r = self.run_analyze(make_args(engine="btc"), torch=True)
        self.assertEqual(r.engine, "BTC transformer (170-chord vocabulary)")
        self.assertTrue(self.mocks["btc"].call_args.kwargs["large_voca"])
        self.mocks["simple"].assert_not_called()

        r = self.run_analyze(make_args(engine="btc", vocab="majmin"), torch=True)
        self.assertEqual(r.engine, "BTC transformer (major/minor vocabulary)")
        self.assertFalse(self.mocks["btc"].call_args.kwargs["large_voca"])

    def test_btc_falls_back_without_torch(self):
        r = self.run_analyze(make_args(engine="btc"), torch=False)
        self.assertEqual(r.engine, "simple chroma templates (major/minor)")
        self.assertEqual(r.notes, ["PyTorch not installed: falling back to the simple engine."])
        self.mocks["btc"].assert_not_called()
        self.mocks["simple"].assert_called_once()

    def test_bar_detection(self):
        r = self.run_analyze(make_args(no_bars=False, beats_per_bar=4))
        self.assertEqual(r.tempo, 120.0)
        self.assertEqual(r.beats_per_bar, 4)
        self.assertEqual(r.meter_src, "set by you")
        self.assertEqual([float(b) for b in r.bars], [0.0, 2.0, 4.0, 6.0, 8.0])
        self.mocks["beats"].assert_called_once()

    def test_bar_detection_auto_meter(self):
        r = self.run_analyze(make_args(no_bars=False))
        expected_bars, expected_bpb = chart.bar_grid(BEATS, 0, LENGTH, r.segments)
        self.assertEqual(r.beats_per_bar, expected_bpb)
        self.assertEqual(list(r.bars), list(expected_bars))
        self.assertEqual(r.meter_src, "auto-detected")

    def test_beginner_level_simplifies_segments_only(self):
        def recognize_sevenths(*_a, **_k):
            return fake_probs(), FRAME_SEC, ["C:maj7", "G:7", "A:min7", "F"]
        with mock.patch.object(engines, "simple_recognize", side_effect=recognize_sevenths):
            with mock.patch.object(analysis, "load_audio", side_effect=fake_audio):
                r = analysis.analyze("song.wav", make_args(level="beginner"))
        self.assertEqual([s[2] for s in r.raw_segments], ["C:maj7", "G:7", "A:min7", "F"])
        self.assertEqual([s[2] for s in r.segments], ["C", "G", "A:min", "F"])

    def test_separate_uses_stems_and_original_mix_for_beats(self):
        r = self.run_analyze(make_args(separate=True, keep_stems="stems", no_bars=False))
        self.assertEqual(r.engine, "simple chroma templates (major/minor), Demucs stems: bass+other")
        self.mocks["sep"].assert_called_once_with("music/song.wav", keep_dir="stems")
        self.mocks["load"].assert_called_once_with("music/song.wav")
        self.mocks["beats"].assert_called_once()


class CliUsesAnalyzeTests(unittest.TestCase):
    def test_process_renders_and_writes_from_result(self):
        segs = [[0.0, 2.0, "C"], [2.0, 4.0, "G:7"]]
        result = analysis.AnalysisResult(
            title="song.wav", engine="simple chroma templates (major/minor)",
            length=4.0, tempo=None, beats_per_bar=4, key="C", bars=[],
            segments=segs, raw_segments=segs,
            notes=["PyTorch not installed: falling back to the simple engine."])
        with tempfile.TemporaryDirectory() as tmp:
            args = make_args(out_dir=tmp, capo=2)
            out, err = io.StringIO(), io.StringIO()
            with mock.patch.object(chordchart, "analyze", return_value=result) as an, \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                chordchart.process("song.wav", args)
            an.assert_called_once_with("song.wav", args)
            info = dict(title="song.wav", engine=result.engine, length=4.0, tempo=None,
                        beats_per_bar=4, meter_src="auto-detected", key="C",
                        capo=2, min_dur=0.6)
            text = chart.render(segs, segs, [], info, transpose=-2, bars_per_line=4)
            self.assertEqual(out.getvalue(), text + "\n")
            self.assertTrue(err.getvalue().startswith(
                "== song.wav\nPyTorch not installed: falling back to the simple engine.\n"))
            with open(os.path.join(tmp, "song.chords.txt"), encoding="utf-8") as f:
                self.assertEqual(f.read(), text)
            with open(os.path.join(tmp, "song.lab")) as f:
                self.assertEqual(f.read(), "0.000 2.000 C\n2.000 4.000 G:7\n")
            with open(os.path.join(tmp, "song.chords.csv")) as f:
                rows = f.read().splitlines()
            self.assertEqual(rows[0], "start_sec,end_sec,chord,chord_as_played")
            self.assertEqual(rows[1:], ["0.00,2.00,C,A#", "2.00,4.00,G7,F7"])

    def test_process_uses_key_set_with_option(self):
        segs = [[0.0, 2.0, "C#"], [2.0, 4.0, "F#"]]
        result = analysis.AnalysisResult(
            title="song.wav", engine="e", length=4.0, tempo=None, beats_per_bar=4,
            key="C#", bars=[], segments=segs, raw_segments=segs,
            key_set=True, key_flats=True)
        with tempfile.TemporaryDirectory() as tmp:
            out = io.StringIO()
            with mock.patch.object(chordchart, "analyze", return_value=result), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                chordchart.process("song.wav", make_args(out_dir=tmp, key="Db"))
        lines = out.getvalue().splitlines()
        self.assertIn("Key (set)   : Db", lines)
        self.assertIn("Chords used : Db  Gb", lines)


class ResultToJsonTests(unittest.TestCase):
    def make_result(self, **overrides):
        fields = dict(
            title="song.wav", engine="simple chroma templates (major/minor)",
            length=np.float64(8.5), tempo=np.float64(120.0), beats_per_bar=3,
            key="E:min", bars=np.array([0.0, 1.5, 3.0]),
            segments=[(0.0, 4.0, "E:min"), (4.0, 8.5, "N")],
            raw_segments=[(0.0, 0.3, "C"), (0.3, 4.0, "E:min"), (4.0, 8.5, "N")],
            notes=["a note"], key_set=True, key_flats=False)
        fields.update(overrides)
        return analysis.AnalysisResult(**fields)

    def test_dict_has_expected_fields(self):
        data = analysis.result_to_dict(self.make_result())
        self.assertEqual(data, {
            "title": "song.wav",
            "engine": "simple chroma templates (major/minor)",
            "length": 8.5,
            "tempo": 120.0,
            "beats_per_bar": 3,
            "key": "E:min",
            "bars": [0.0, 1.5, 3.0],
            "segments": [{"start": 0.0, "end": 4.0, "chord": "E:min"},
                         {"start": 4.0, "end": 8.5, "chord": "N"}],
            "raw_segments": [{"start": 0.0, "end": 0.3, "chord": "C"},
                             {"start": 0.3, "end": 4.0, "chord": "E:min"},
                             {"start": 4.0, "end": 8.5, "chord": "N"}],
        })
        self.assertIs(type(data["length"]), float)
        self.assertIs(type(data["bars"][0]), float)

    def test_json_round_trips_and_handles_missing_values(self):
        result = self.make_result(tempo=None, key=None, bars=[],
                                  segments=[], raw_segments=[])
        text = analysis.result_to_json(result)
        self.assertTrue(text.endswith("}\n"))
        data = json.loads(text)
        self.assertIsNone(data["tempo"])
        self.assertIsNone(data["key"])
        self.assertEqual(data["bars"], [])
        self.assertEqual(data["segments"], [])

    def test_non_finite_numbers_become_null(self):
        data = json.loads(analysis.result_to_json(
            self.make_result(tempo=float("nan"), length=float("inf"))))
        self.assertIsNone(data["tempo"])
        self.assertIsNone(data["length"])

    def test_result_is_not_modified(self):
        result = self.make_result()
        segs = list(result.segments)
        analysis.result_to_dict(result)
        self.assertEqual(result.segments, segs)


if __name__ == "__main__":
    unittest.main()
