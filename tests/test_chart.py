"""Unit tests for chordlib.chart using synthetic segments (no audio, no BTC model)."""
import copy
import unittest

from chordlib import chart


def make_info(**overrides):
    info = dict(title="demo.wav", engine="test engine", length=10.0, tempo=96.0,
                beats_per_bar=4, meter_src="auto-detected", key="G", capo=0, min_dur=0.6)
    info.update(overrides)
    return info


# G | D | Em | C, one 2.5 s bar each (96 BPM, 4/4)
SEGS = [[0.0, 2.5, "G"], [2.5, 5.0, "D"], [5.0, 7.5, "E:min"], [7.5, 10.0, "C"]]
BARS = [0.0, 2.5, 5.0, 7.5, 10.0]


class ParseAndDisplayTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(chart.parse("C"), (0, "maj"))
        self.assertEqual(chart.parse("A:min7"), (9, "min7"))
        self.assertEqual(chart.parse("N"), (None, "N"))
        self.assertEqual(chart.parse("X"), (None, "X"))

    def test_display_qualities(self):
        self.assertEqual(chart.display("C"), "C")
        self.assertEqual(chart.display("E:min"), "Em")
        self.assertEqual(chart.display("A:min7"), "Am7")
        self.assertEqual(chart.display("G:7"), "G7")
        self.assertEqual(chart.display("B:hdim7"), "Bm7b5")
        self.assertEqual(chart.display("D:sus4"), "Dsus4")

    def test_display_no_chord_and_unknown(self):
        self.assertEqual(chart.display("N"), "N.C.")
        self.assertEqual(chart.display("X"), "?")

    def test_display_transpose_wraps_around_the_octave(self):
        self.assertEqual(chart.display("G", transpose=2), "A")
        self.assertEqual(chart.display("B", transpose=1), "C")
        self.assertEqual(chart.display("A", transpose=-2), "G")  # capo 2 shape

    def test_display_flats(self):
        self.assertEqual(chart.display("A#"), "A#")
        self.assertEqual(chart.display("A#", flats=True), "Bb")
        self.assertEqual(chart.display("C#:min", flats=True), "Dbm")

    def test_display_beginner_reduces_to_triads(self):
        self.assertEqual(chart.display("G:7", beginner=True), "G")
        self.assertEqual(chart.display("A:min7", beginner=True), "Am")
        self.assertEqual(chart.display("B:hdim7", beginner=True), "Bdim")
        self.assertEqual(chart.display("D:sus4", beginner=True), "Dsus4")


class TransposeLabelTests(unittest.TestCase):
    def test_transpose_label(self):
        self.assertEqual(chart.transpose_label("A:min7", 2), "B:min7")
        self.assertEqual(chart.transpose_label("G", 5), "C")
        self.assertEqual(chart.transpose_label("C", -1), "B")
        self.assertEqual(chart.transpose_label("F#:min", 11), "F:min")
        self.assertEqual(chart.transpose_label("D", 0), "D")

    def test_no_chord_labels_are_unchanged(self):
        self.assertEqual(chart.transpose_label("N", 3), "N")
        self.assertEqual(chart.transpose_label("X", -4), "X")

    def test_transpose_segments_copies(self):
        segs = [[0.0, 1.0, "C"], [1.0, 2.0, "N"], [2.0, 3.0, "A:min"]]
        before = copy.deepcopy(segs)
        out = chart.transpose_segments(segs, 2)
        self.assertEqual(out, [[0.0, 1.0, "D"], [1.0, 2.0, "N"], [2.0, 3.0, "B:min"]])
        self.assertEqual(segs, before)

    def test_render_transposed_line_only_when_shifted(self):
        plain = chart.render(SEGS, SEGS, BARS, make_info())
        self.assertNotIn("Transposed", plain)
        shifted = chart.render(SEGS, SEGS, BARS, make_info(transposed=-3))
        self.assertIn("Transposed  : -3 semitones", shifted)


class MergeShortTests(unittest.TestCase):
    def test_nothing_short_is_unchanged(self):
        segs = [[0.0, 2.0, "G"], [2.0, 4.0, "D"]]
        self.assertEqual(chart.merge_short(segs, 0.6), segs)

    def test_short_middle_joins_longer_neighbour(self):
        segs = [[0.0, 2.0, "G"], [2.0, 2.3, "C"], [2.3, 5.0, "D"]]
        self.assertEqual(chart.merge_short(segs, 0.6), [[0.0, 2.0, "G"], [2.0, 5.0, "D"]])

    def test_short_first_and_last_join_their_only_neighbour(self):
        self.assertEqual(chart.merge_short([[0.0, 0.2, "N"], [0.2, 3.0, "G"]], 0.6),
                         [[0.0, 3.0, "G"]])
        self.assertEqual(chart.merge_short([[0.0, 3.0, "G"], [3.0, 3.4, "D"]], 0.6),
                         [[0.0, 3.4, "G"]])

    def test_repeats_merge_after_a_blip_is_absorbed(self):
        segs = [[0.0, 2.0, "G"], [2.0, 2.2, "C"], [2.2, 4.0, "G"]]
        self.assertEqual(chart.merge_short(segs, 0.6), [[0.0, 4.0, "G"]])

    def test_single_short_segment_is_kept(self):
        self.assertEqual(chart.merge_short([[0.0, 0.3, "G"]], 0.6), [[0.0, 0.3, "G"]])

    def test_input_is_not_modified(self):
        segs = [[0.0, 2.0, "G"], [2.0, 2.2, "C"], [2.2, 4.0, "G"]]
        before = copy.deepcopy(segs)
        chart.merge_short(segs, 0.6)
        self.assertEqual(segs, before)

    def test_reduce_labels_beginner_merges_reduced_repeats(self):
        segs = [[0.0, 1.0, "G:7"], [1.0, 2.0, "G"], [2.0, 3.0, "A:min7"]]
        self.assertIs(chart.reduce_labels(segs, False), segs)
        self.assertEqual(chart.reduce_labels(segs, True),
                         [[0.0, 2.0, "G"], [2.0, 3.0, "A:min"]])


class RenderTests(unittest.TestCase):
    def lines(self, text):
        return text.splitlines()

    def test_header_bar_view_and_timeline(self):
        text = chart.render(SEGS, SEGS, BARS, make_info())
        lines = self.lines(text)
        self.assertTrue(text.endswith("\n"))
        self.assertEqual(lines[0], "CHORD CHART  -  demo.wav")
        self.assertIn("Engine      : test engine", lines)
        self.assertIn("Length      : 0:10.0", lines)
        self.assertIn("Tempo       : ~96 BPM, 4/4 (auto-detected)", lines)
        self.assertIn("Key (guess) : G", lines)
        self.assertIn("Chords used : G  D  Em  C", lines)
        self.assertIn("0:00.0  bar   1  | G       | D       | Em      | C       |", lines)
        self.assertIn("  0:00.0 -   0:02.5   G          (2.5s)", lines)
        self.assertIn("  0:05.0 -   0:07.5   Em         (2.5s)", lines)
        self.assertIn("Raw model output had 4 chord changes; the simplified view has 4.", lines)
        self.assertNotIn("Capo", text)

    def test_capo_shows_shapes_with_flat_spelling(self):
        text = chart.render(SEGS, SEGS, BARS, make_info(capo=2), transpose=-2)
        lines = self.lines(text)
        self.assertIn("Key (guess) : G", lines)
        self.assertIn("Capo        : 2  (chord names below are the SHAPES to play, in F)", lines)
        self.assertIn("Chords used : F  C  Dm  Bb", lines)
        self.assertIn("0:00.0  bar   1  | F       | C       | Dm      | Bb      |", lines)

    def test_beginner_level_shows_triads(self):
        segs = [[0.0, 5.0, "G:7"], [5.0, 10.0, "A:min7"]]
        text = chart.render(segs, segs, [], make_info(), beginner=True)
        self.assertIn("Chords used : G  Am", self.lines(text))
        self.assertNotIn("G7", text)
        self.assertNotIn("Am7", text)

    def test_without_bars_or_tempo_the_bar_view_is_skipped(self):
        text = chart.render(SEGS, SEGS, [], make_info(tempo=None))
        self.assertNotIn("BAR VIEW", text)
        self.assertNotIn("Tempo", text)
        self.assertIn("SIMPLIFIED TIMELINE", text)

    def test_split_bar_lists_both_chords(self):
        segs = [[0.0, 2.0, "G"], [2.0, 4.0, "D"]]
        self.assertEqual(chart.bar_contents(segs, 0.0, 4.0), ["G", "D"])
        text = chart.render(segs, segs, [0.0, 4.0], make_info(length=4.0))
        self.assertIn("0:00.0  bar   1  | G D     |", self.lines(text))

    def test_no_chord_is_left_out_of_chords_used(self):
        segs = SEGS + [[10.0, 12.0, "N"]]
        text = chart.render(segs, segs, [], make_info(length=12.0))
        self.assertIn("Chords used : G  D  Em  C", self.lines(text))
        self.assertIn("N.C.", text)

    def test_flat_key_is_spelled_with_flats(self):
        segs = [[0.0, 4.0, "A#"], [4.0, 8.0, "D#"]]
        text = chart.render(segs, segs, [], make_info(key="A#", length=8.0))
        lines = self.lines(text)
        self.assertIn("Key (guess) : Bb", lines)
        self.assertIn("Chords used : Bb  Eb", lines)


class KeyOverrideTests(unittest.TestCase):
    def test_parse_key_accepts_common_spellings(self):
        for text, expected in [
            ("C", ("C", None)), ("Bb", ("A#", True)), ("F#m", ("F#:min", False)),
            ("bb", ("A#", True)), ("Am", ("A:min", None)), ("Ebmin", ("D#:min", True)),
            ("G minor", ("G:min", None)), ("D major", ("D", None)), ("Gb", ("F#", True)),
            ("A:min", ("A:min", None)), (" Db ", ("C#", True)),
        ]:
            with self.subTest(text=text):
                self.assertEqual(chart.parse_key(text), expected)

    def test_parse_key_rejects_invalid_keys(self):
        for text in ["", "H", "X", "Bbb", "C##", "Cb", "E#", "Fx", "Cmaj7", "G7", "CM", "Am!"]:
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    chart.parse_key(text)

    def render_with_key(self, text, segs, **kw):
        key, flats = chart.parse_key(text)
        info = make_info(key=key, key_set=True, key_flats=flats, **kw.pop("info", {}))
        return chart.render(segs, segs, [], info, **kw).splitlines()

    def test_set_key_replaces_the_key_line_and_spelling(self):
        segs = [[0.0, 4.0, "A#"], [4.0, 8.0, "D#"]]
        lines = self.render_with_key("A#", segs)
        self.assertIn("Key (set)   : A#", lines)
        self.assertIn("Chords used : A#  D#", lines)
        lines = self.render_with_key("Bb", segs)
        self.assertIn("Key (set)   : Bb", lines)
        self.assertIn("Chords used : Bb  Eb", lines)

    def test_set_natural_key_uses_the_usual_spelling(self):
        segs = [[0.0, 4.0, "F"], [4.0, 8.0, "A#"]]
        lines = self.render_with_key("F", segs)
        self.assertIn("Key (set)   : F", lines)
        self.assertIn("Chords used : F  Bb", lines)

    def test_set_sharp_minor_key(self):
        segs = [[0.0, 4.0, "F#:min"], [4.0, 8.0, "C#"]]
        lines = self.render_with_key("F#m", segs)
        self.assertIn("Key (set)   : F#m", lines)
        self.assertIn("Chords used : F#m  C#", lines)

    def test_set_key_with_capo_spells_shapes_by_shape_key(self):
        segs = [[0.0, 4.0, "A"], [4.0, 8.0, "D"]]
        lines = self.render_with_key("A", segs, info=dict(capo=4), transpose=-4)
        self.assertIn("Key (set)   : A", lines)
        self.assertIn("Capo        : 4  (chord names below are the SHAPES to play, in F)", lines)
        self.assertIn("Chords used : F  Bb", lines)

    def test_default_key_line_unchanged_without_key_set(self):
        lines = chart.render(SEGS, SEGS, [], make_info(key_flats=None)).splitlines()
        self.assertIn("Key (guess) : G", lines)


if __name__ == "__main__":
    unittest.main()
