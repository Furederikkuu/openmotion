import json
import unittest

from reelkit_engine.proofread import build_prompt, proofread_segments
from reelkit_engine.speech import whisper_language


def seg(i, text, start, end):
    return {"id": i, "start": start, "end": end, "text": text,
            "words": [{"text": w, "start": start, "end": end} for w in text.split()]}


class ProofreadTests(unittest.TestCase):
    def setUp(self):
        self.segs = [seg(0, "La pasantina si tocas", 0.0, 2.0), seg(1, "Puro dandel na to guys", 2.0, 4.0),
                     seg(2, "Let's go", 4.0, 5.0)]

    def test_fixes_lines_and_keeps_timing(self):
        answer = json.dumps({"lines": ["", "Puro released na 'to guys", "Let's go"]})
        out, changed = proofread_segments(self.segs, "taglish", ["Lokal Garage"], ask=lambda p: "Here:\n" + answer)
        self.assertEqual(changed, 2)
        self.assertEqual([s["text"] for s in out], ["Puro released na 'to guys", "Let's go"])
        self.assertEqual((out[0]["start"], out[0]["end"]), (2.0, 4.0))
        self.assertEqual([s["id"] for s in out], [0, 1])
        self.assertEqual(out[0]["words"][2]["text"], "na")
        self.assertIs(out[1]["words"], self.segs[2]["words"])

    def test_wrong_line_count_is_refused(self):
        calls = []

        def ask(p):
            calls.append(p)
            return json.dumps({"lines": ["only one"]})

        with self.assertRaises(RuntimeError):
            proofread_segments(self.segs, "taglish", [], ask=ask)
        self.assertEqual(len(calls), 2)

    def test_prompt_mentions_language_and_vocab(self):
        p = build_prompt(["a", "b"], "tl", ["Lokal Garage"])
        self.assertIn("Tagalog/Filipino", p)
        self.assertIn("- Lokal Garage", p)
        self.assertIn("exactly 2 lines", p)
        self.assertIn("Never translate", build_prompt(["a"], "taglish", []))

    def test_signed_out_message(self):
        from types import SimpleNamespace
        from unittest import mock
        from reelkit_engine import proofread

        fake = SimpleNamespace(returncode=1, stdout='{"type":"result","is_error":true,"result":"Not logged in · Please run /login"}', stderr="")
        with mock.patch.object(proofread, "find_claude", return_value="claude"), \
                mock.patch.object(proofread.subprocess, "run", return_value=fake):
            with self.assertRaisesRegex(RuntimeError, "isn't signed in"):
                proofread.ask_claude("x")

    def test_language_choices(self):
        self.assertEqual(whisper_language("taglish"), "tl")
        self.assertEqual(whisper_language("tl"), "tl")
        self.assertEqual(whisper_language("en"), "en")


if __name__ == "__main__":
    unittest.main()
