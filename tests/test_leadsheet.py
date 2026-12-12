"""Unit tests for chordlib.leadsheet.render_lead_sheet_html() with synthetic results."""
import re
import unittest
from html.parser import HTMLParser

from chordlib.analysis import AnalysisResult
from chordlib.leadsheet import render_lead_sheet_html


def make_result(**overrides):
    # five 2-second bars at 120 BPM: C | G | A:min | F | F then G:7 mid-bar
    fields = dict(
        title="My Song.mp3", engine="simple chroma templates (major/minor)",
        length=10.0, tempo=120.0, beats_per_bar=4, key="C",
        bars=[0.0, 2.0, 4.0, 6.0, 8.0, 10.0],
        segments=[(0.0, 2.0, "C"), (2.0, 4.0, "G"), (4.0, 6.0, "A:min"),
                  (6.0, 9.0, "F"), (9.0, 10.0, "G:7")],
        raw_segments=[(0.0, 10.0, "C")])
    fields.update(overrides)
    return AnalysisResult(**fields)


class _Collector(HTMLParser):
    """Collects tags with their attributes, and checks the document parses."""

    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def bars_of(page):
    """[(bar number, [chord names], slash count)] in page order."""
    out = []
    for m in re.finditer(r'<div class="bar[^"]*"><div class="num">(\d+)</div>'
                         r'<div class="chords">(.*?)</div><div class="slashes">(.*?)</div>', page):
        out.append((int(m.group(1)), re.findall(r"<b>(.*?)</b>", m.group(2)),
                    m.group(3).count("/")))
    return out


class LeadSheetTests(unittest.TestCase):
    def test_page_is_complete_html(self):
        page = render_lead_sheet_html(make_result())
        self.assertTrue(page.startswith("<!DOCTYPE html>"))
        self.assertIn('<meta charset="utf-8">', page)
        self.assertTrue(page.rstrip().endswith("</html>"))
        parser = _Collector()
        parser.feed(page)
        parser.close()
        self.assertIn("style", [t for t, _ in parser.tags])

    def test_header_shows_title_key_tempo_time_and_length(self):
        page = render_lead_sheet_html(make_result())
        self.assertIn("<h1>My Song</h1>", page)
        self.assertIn("<title>My Song - lead sheet</title>", page)
        self.assertIn("Key: <b>C</b>", page)
        self.assertIn("Tempo: <b>~120 BPM</b>", page)
        self.assertIn("Time: <b>4/4</b>", page)
        self.assertIn("Length: <b>0:10.0</b>", page)

    def test_chords_used_most_played_first(self):
        page = render_lead_sheet_html(make_result())
        used = re.search(r'<p class="used">Chords used: (.*?)</p>', page).group(1)
        self.assertEqual(re.findall(r"<b>(.*?)</b>", used), ["F", "C", "G", "Am", "G7"])

    def test_bar_grid_four_per_row_with_numbers_chords_and_slashes(self):
        page = render_lead_sheet_html(make_result())
        self.assertEqual(bars_of(page), [
            (1, ["C"], 4), (2, ["G"], 4), (3, ["Am"], 4), (4, ["F"], 4), (5, ["F", "G7"], 4)])
        rows = re.findall(r'<div class="row">(.*?)\n</div>', page, re.S)
        self.assertEqual([row.count('class="bar') for row in rows], [4, 1])
        self.assertIn("color: #aaa", page)  # grey slashes
        self.assertIn("font-weight: bold", page)

    def test_slashes_follow_time_signature(self):
        page = render_lead_sheet_html(make_result(beats_per_bar=3))
        self.assertIn("Time: <b>3/4</b>", page)
        self.assertTrue(all(n == 3 for _, _, n in bars_of(page)))

    def test_only_last_bar_has_final_double_barline(self):
        page = render_lead_sheet_html(make_result())
        self.assertEqual(page.count('class="bar final"'), 1)
        self.assertIn('<div class="bar final"><div class="num">5</div>', page)
        self.assertRegex(page, r"\.bar\.final \{[^}]*double")

    def test_auto_transcription_note(self):
        page = render_lead_sheet_html(make_result())
        self.assertIn('<p class="note">Auto-transcribed', page)

    def test_every_text_value_is_escaped(self):
        evil = '<script>alert("x")</script>&'
        page = render_lead_sheet_html(make_result(title=evil + ".wav", engine=evil))
        self.assertNotIn("<script>", page)
        self.assertNotIn('alert("x")', page)
        self.assertIn("&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;&amp;", page)

    def test_no_external_files_or_network_requests(self):
        page = render_lead_sheet_html(make_result()).lower()
        for needle in ("http:", "https:", "//", "src=", "href=", "<link", "@import",
                       "url(", "<script", "<img", "<iframe"):
            self.assertNotIn(needle, page)

    def test_key_spelling_follows_key_and_user_choice(self):
        segs = [(0.0, 2.0, "A#"), (2.0, 4.0, "D#")]
        page = render_lead_sheet_html(make_result(key="A#", segments=segs, bars=[0.0, 2.0, 4.0]))
        self.assertIn("Key: <b>Bb</b>", page)
        self.assertEqual([c for _, c, _ in bars_of(page)], [["Bb"], ["Eb"]])
        page = render_lead_sheet_html(make_result(key="A#", key_flats=False, segments=segs,
                                                  bars=[0.0, 2.0, 4.0]))
        self.assertIn("Key: <b>A#</b>", page)

    def test_without_bars_or_tempo_or_key(self):
        page = render_lead_sheet_html(make_result(bars=[], tempo=None, key=None,
                                                  segments=[(0.0, 4.0, "C"), (4.0, 10.0, "N")]))
        self.assertIn("Tempo: <b>unknown</b>", page)
        self.assertIn("Key: <b>unknown</b>", page)
        self.assertEqual(bars_of(page), [(1, ["C"], 4), (2, ["N.C."], 4)])
        self.assertEqual(page.count('class="bar final"'), 1)


if __name__ == "__main__":
    unittest.main()
