import unittest

from reelkit_engine import cuts
from reelkit_engine.cli import captions_srt


class CutTests(unittest.TestCase):
    def test_short_pauses_are_kept_long_ones_cut(self):
        keep = cuts.keep_ranges([(1.0, 2.0), (2.3, 3.0), (5.0, 6.0)], 10.0, pad=0.0, max_gap=0.35)
        self.assertEqual(keep, [(1.0, 3.0), (5.0, 6.0)])

    def test_padding_is_clamped_to_media(self):
        self.assertEqual(cuts.keep_ranges([(0.02, 1.0)], 1.03, pad=0.1), [(0.0, 1.03)])

    def test_subtract_splits_a_range(self):
        self.assertEqual(cuts.subtract([(0.0, 4.0)], [(1.0, 1.5)]), [(0.0, 1.0), (1.5, 4.0)])

    def test_fillers_detected_case_and_punctuation_insensitive(self):
        segs = [{"words": [{"text": "So,", "start": 0, "end": 0.3}, {"text": "Uhm...", "start": 0.3, "end": 0.6}]}]
        self.assertEqual(cuts.filler_cuts(segs), [(0.3, 0.6)])
        self.assertEqual(cuts.filler_cuts(segs, {"so"}), [(0, 0.3), (0.3, 0.6)])

    def test_remap_shifts_words_and_drops_removed(self):
        keep = [(1.0, 2.0), (3.0, 4.0)]
        segs = [{"words": [
            {"text": "a", "start": 1.2, "end": 1.4},
            {"text": "gone", "start": 2.3, "end": 2.6},
            {"text": "b", "start": 3.1, "end": 3.5},
        ]}]
        out = cuts.remap_segments(segs, keep)
        self.assertEqual([w["text"] for w in out[0]["words"]], ["a", "b"])
        self.assertEqual(out[0]["words"][1]["start"], 1.1)

    def test_srt_groups_words(self):
        segs = [{"words": [{"text": w, "start": i, "end": i + 1} for i, w in enumerate("one two three four five".split())]}]
        srt = captions_srt(segs, max_words=4)
        self.assertIn("00:00:00,000 --> 00:00:04,000\none two three four", srt)
        self.assertIn("five", srt.split("\n\n")[1] if "\n\n" in srt else srt)


if __name__ == "__main__":
    unittest.main()
