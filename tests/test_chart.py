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


class NashvilleTests(unittest.TestCase):
    def test_diatonic_numbers_in_a_major_key(self):
        for label, expected in [("C", "1"), ("D:min", "2m"), ("E:min", "3m"), ("F", "4"),
                                ("G", "5"), ("A:min", "6m"), ("B:dim", "7dim")]:
            with self.subTest(label=label):
                self.assertEqual(chart.nashville(label, "C"), expected)

    def test_chromatic_roots_use_flat_degrees(self):
        for label, expected in [("A#", "b7"), ("G#", "b6"), ("D#", "b3"), ("C#", "b2"),
                                ("F#:min7", "b5m7")]:
            with self.subTest(label=label):
                self.assertEqual(chart.nashville(label, "C"), expected)

    def test_numbers_are_relative_to_the_key(self):
        self.assertEqual(chart.nashville("C", "G"), "4")
        self.assertEqual(chart.nashville("F", "G"), "b7")
        self.assertEqual(chart.nashville("A#", "A#"), "1")
        self.assertEqual(chart.nashville("D#:min", "F#"), "6m")

    def test_minor_key_tonic_is_one(self):
        self.assertEqual(chart.nashville("A:min", "A:min"), "1m")
        self.assertEqual(chart.nashville("C", "A:min"), "b3")
        self.assertEqual(chart.nashville("G", "A:min"), "b7")
        self.assertEqual(chart.nashville("E:7", "A:min"), "5(7)")

    def test_qualities_starting_with_a_digit_are_bracketed(self):
        self.assertEqual(chart.nashville("G:7", "C"), "5(7)")
        self.assertEqual(chart.nashville("C:maj6", "C"), "1(6)")
        self.assertEqual(chart.nashville("F:maj7", "C"), "4maj7")
        self.assertEqual(chart.nashville("D:min7", "C"), "2m7")
        self.assertEqual(chart.nashville("G:sus4", "C"), "5sus4")

    def test_no_chord_unknown_and_beginner(self):
        self.assertEqual(chart.nashville("N", "C"), "N.C.")
        self.assertEqual(chart.nashville("X", "C"), "?")
        self.assertEqual(chart.nashville("G:7", "C", beginner=True), "5")
        self.assertEqual(chart.nashville("A:min7", "C", beginner=True), "6m")


class NumberViewTests(unittest.TestCase):
    # G | D | Em | C | F | D C  in G, five full bars and a split bar
    SEGS = SEGS + [[10.0, 12.5, "F"], [12.5, 13.75, "D:7"], [13.75, 15.0, "C"]]
    BARS = BARS + [12.5, 15.0]

    def render(self, **kw):
        info = make_info(length=15.0, **kw.pop("info", {}))
        return chart.render(self.SEGS, self.SEGS, self.BARS, info, **kw)

    def test_default_output_has_no_number_view(self):
        text = self.render()
        self.assertNotIn("NUMBER VIEW", text)
        self.assertEqual(text, self.render(numbers=False))

    def test_number_view_follows_the_bar_view(self):
        lines = self.render(numbers=True).splitlines()
        i = lines.index("NUMBER VIEW  (Nashville numbers, 1 = G)")
        self.assertGreater(i, lines.index("0:10.0  bar   5  | F       | D7 C    |"))
        self.assertLess(i, lines.index(
            "SIMPLIFIED TIMELINE  (repeated chords merged, blips under 0.6s removed)"))
        self.assertEqual(lines[i + 1], "-" * 72)
        self.assertEqual(lines[i + 2], "0:00.0  bar   1  | 1       | 5       | 6m      | 4       |")
        self.assertEqual(lines[i + 3], "0:10.0  bar   5  | b7      | 5(7) 4  |")
        self.assertEqual(lines[i + 4], "")

    def test_only_the_number_section_is_added(self):
        plain = self.render().splitlines()
        numbered = self.render(numbers=True).splitlines()
        i = numbered.index("NUMBER VIEW  (Nashville numbers, 1 = G)")
        self.assertEqual(numbered[:i] + numbered[i + 5:], plain)

    def test_numbers_are_unchanged_by_capo(self):
        lines = self.render(numbers=True, info=dict(capo=2), transpose=-2).splitlines()
        self.assertIn("0:00.0  bar   1  | F       | C       | Dm      | Bb      |", lines)
        self.assertIn("NUMBER VIEW  (Nashville numbers, 1 = G)", lines)
        self.assertIn("0:00.0  bar   1  | 1       | 5       | 6m      | 4       |", lines)

    def test_bars_per_line_and_beginner(self):
        lines = self.render(numbers=True, bars_per_line=2, beginner=True).splitlines()
        i = lines.index("NUMBER VIEW  (Nashville numbers, 1 = G)")
        self.assertEqual(lines[i + 2:i + 5], [
            "0:00.0  bar   1  | 1       | 5       |",
            "0:05.0  bar   3  | 6m      | 4       |",
            "0:10.0  bar   5  | b7      | 5 4     |",
        ])

    def test_flat_key_name_in_heading(self):
        segs = [[0.0, 2.5, "A#"], [2.5, 5.0, "D#"]]
        text = chart.render(segs, segs, [0.0, 2.5, 5.0], make_info(key="A#", length=5.0),
                            numbers=True)
        lines = text.splitlines()
        self.assertIn("NUMBER VIEW  (Nashville numbers, 1 = Bb)", lines)
        self.assertIn("0:00.0  bar   1  | 1       | 4       |", lines)

    def test_no_bars_means_no_number_view(self):
        text = chart.render(SEGS, SEGS, [], make_info(), numbers=True)
        self.assertNotIn("NUMBER VIEW", text)


class CompactTests(unittest.TestCase):
    # verse G D Em C twice, chorus C D twice, verse once more, then a lone G bar
    PROG = ["G", "D", "E:min", "C"] * 2 + ["C", "D"] * 4 + ["G", "D", "E:min", "C", "G"]
    SEGS = [[2.5 * i, 2.5 * (i + 1), lab] for i, lab in enumerate(PROG)]
    BARS = [2.5 * i for i in range(len(PROG) + 1)]

    def render(self, **kw):
        info = make_info(length=self.BARS[-1])
        return chart.render(self.SEGS, self.SEGS, self.BARS, info, **kw)

    def bar_rows(self, text, heading="BAR VIEW"):
        lines = text.splitlines()
        i = next(n for n, line in enumerate(lines) if line.startswith(heading))
        j = lines.index("", i)
        return lines[i + 2:j]

    def test_default_output_is_unchanged(self):
        text = self.render()
        self.assertEqual(text, self.render(compact=False))
        self.assertNotIn(" x2", text)
        self.assertEqual(len(self.bar_rows(text)), 6)

    def test_repeated_lines_collapse_with_counts(self):
        self.assertEqual(self.bar_rows(self.render(compact=True)), [
            "0:00.0  bar   1  | G       | D       | Em      | C       |  x2",
            "0:20.0  bar   9  | C       | D       | C       | D       |  x2",
            "0:40.0  bar  17  | G       | D       | Em      | C       |",
            "0:50.0  bar  21  | G       |",
        ])

    def test_three_repeats_and_bars_per_line(self):
        rows = self.bar_rows(self.render(compact=True, bars_per_line=2))
        self.assertEqual(rows, [
            "0:00.0  bar   1  | G       | D       |",
            "0:05.0  bar   3  | Em      | C       |",
            "0:10.0  bar   5  | G       | D       |",
            "0:15.0  bar   7  | Em      | C       |",
            "0:20.0  bar   9  | C       | D       |  x4",
            "0:40.0  bar  17  | G       | D       |",
            "0:45.0  bar  19  | Em      | C       |",
            "0:50.0  bar  21  | G       |",
        ])
        # one bar per line: only the C C across the verse/chorus join repeats
        rows = self.bar_rows(self.render(compact=True, bars_per_line=1))
        self.assertEqual(len(rows), 20)
        self.assertEqual(rows[7:9], ["0:17.5  bar   8  | C       |  x2",
                                     "0:22.5  bar  10  | D       |"])
        self.assertEqual([r for r in rows if r.endswith("x2")], [rows[7]])

    def test_only_the_bar_view_changes(self):
        plain = self.render().splitlines()
        compact = self.render(compact=True).splitlines()
        i = plain.index("BAR VIEW  (each | ... | is one bar; two names = chord change mid-bar)")
        self.assertEqual(compact[:i + 2], plain[:i + 2])
        self.assertEqual(compact[i + 6:], plain[i + 8:])

    def test_number_view_is_compacted_too(self):
        rows = self.bar_rows(self.render(compact=True, numbers=True), "NUMBER VIEW")
        self.assertEqual(rows[:2], [
            "0:00.0  bar   1  | 1       | 5       | 6m      | 4       |  x2",
            "0:20.0  bar   9  | 4       | 5       | 4       | 5       |  x2",
        ])

    def test_capo_shapes_are_compared(self):
        rows = self.bar_rows(self.render(compact=True, transpose=-2))
        self.assertEqual(rows[0], "0:00.0  bar   1  | F       | C       | Dm      | Bb      |  x2")


class ChordProTests(unittest.TestCase):
    def test_directives_and_one_line_per_bar_row(self):
        text = chart.render_chordpro(SEGS, BARS, make_info(), bars_per_line=2)
        self.assertEqual(text.splitlines(),
                         ["{title: demo}", "{key: G}", "{tempo: 96}", "",
                          "| [G] | [D] |", "| [Em] | [C] |"])

    def test_split_bar_has_two_bracketed_chords(self):
        segs = [[0.0, 1.25, "G"], [1.25, 2.5, "D:7"], [2.5, 5.0, "C"]]
        text = chart.render_chordpro(segs, [0.0, 2.5, 5.0], make_info())
        self.assertIn("| [G] [D7] | [C] |", text.splitlines())

    def test_capo_shapes_and_sounding_key(self):
        text = chart.render_chordpro(SEGS, BARS, make_info(capo=2), transpose=-2)
        lines = text.splitlines()
        self.assertIn("{key: G}", lines)
        self.assertIn("{capo: 2}", lines)
        self.assertIn("| [F] | [C] | [Dm] | [Bb] |", lines)

    def test_no_tempo_no_capo_and_no_bars(self):
        segs = SEGS + [[10.0, 11.0, "N"]]
        text = chart.render_chordpro(segs, [], make_info(tempo=None), bars_per_line=4)
        self.assertEqual(text.splitlines(),
                         ["{title: demo}", "{key: G}", "", "[G] [D] [Em] [C]", "[N.C.]"])

    def test_flat_key_spelling_and_beginner(self):
        segs = [[0.0, 2.5, "A#:maj7"], [2.5, 5.0, "D#"]]
        text = chart.render_chordpro(segs, [0.0, 2.5, 5.0],
                                     make_info(key="A#", title="x"), beginner=True)
        self.assertEqual(text.splitlines(),
                         ["{title: x}", "{key: Bb}", "{tempo: 96}", "", "| [Bb] | [Eb] |"])


if __name__ == "__main__":
    unittest.main()
