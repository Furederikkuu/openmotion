import unittest

import numpy as np

from reelkit_engine.speech import CORRECTIONS, Phrase, apply_corrections, clean_text, is_hallucination, load_corrections, split_long


class SpeechTests(unittest.TestCase):
    def test_long_phrase_split_under_whisper_window(self):
        sr = 16000
        audio = np.random.default_rng(0).normal(0, 0.1, sr * 34).astype(np.float32)
        audio[int(20.0 * sr): int(20.2 * sr)] = 0  # a quiet moment to cut at
        parts = split_long([Phrase(0.0, 33.1)], audio, limit=25.0)
        self.assertEqual(len(parts), 2)
        self.assertTrue(all(p.end - p.start <= 25.0 for p in parts))
        self.assertAlmostEqual(parts[0].end, 20.1, delta=0.1)
        self.assertEqual(parts[-1].end, 33.1)

    def test_music_notes_removed(self):
        self.assertEqual(clean_text("[musika] Kanina pa (Singing) ♪ la la la ♪ boss"), "Kanina pa boss")
        self.assertEqual(clean_text("[Music]"), "")

    def test_made_up_lines_dropped(self):
        self.assertTrue(is_hallucination("Thank you very much."))
        self.assertTrue(is_hallucination("Thank you. Thank you very much."))
        self.assertTrue(is_hallucination("I don't think you should watch video."))
        self.assertFalse(is_hallucination("Thank you po, boss"))

    def test_corrections(self):
        self.assertEqual(apply_corrections("Dandil na sila boss", CORRECTIONS), "Released na sila boss")
        self.assertEqual(apply_corrections("Puro dandel na 'to", CORRECTIONS), "Puro released na 'to")
        self.assertEqual(apply_corrections("gusto nyo madandil si", CORRECTIONS), "gusto nyo ma-release si")
        self.assertEqual(apply_corrections("Daniel, dandiling", CORRECTIONS), "Daniel, dandiling")
        self.assertEqual(apply_corrections("si Local Garage, assurance piece of mine", CORRECTIONS),
                         "si Lokal Garage, assurance, peace of mind")

    def test_user_corrections_file(self):
        import tempfile, os
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
            f.write("# note\nLocal Garage = Lokal Garage\nbad line\n")
        try:
            fixes = load_corrections(f.name)
        finally:
            os.unlink(f.name)
        self.assertEqual(apply_corrections("si local garage na", fixes), "si Lokal Garage na")


if __name__ == "__main__":
    unittest.main()
