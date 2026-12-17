import copy
import unittest

from reelkit_engine.autoedit import quick_auto_edit, validate
from tests.test_render import project


def talky():
    p = project()
    words = [{"text": w, "start": i * 0.5, "end": i * 0.5 + 0.4} for i, w in enumerate(
        "This is the hook. Then a much longer second sentence follows here and keeps going on".split())]
    p["tracks"][0]["clips"] = [{"id": "a", "start": 0, "in": 0, "out": 10}]
    p["source"]["duration"] = 12
    p["tracks"][1]["clips"] = [{"id": "c", "start": 0, "end": words[-1]["end"], "text": "x", "words": words}]
    p["tracks"][2]["clips"] = []
    return p


class AutoEditTests(unittest.TestCase):
    def test_splits_alternate_punch_and_hook(self):
        p = talky()
        r = quick_auto_edit(p, every=3)
        clips = p["tracks"][0]["clips"]
        self.assertGreaterEqual(r["splits"], 2)
        self.assertEqual(clips[0]["out"], clips[1]["in"])  # no frames lost
        self.assertNotIn("zoom", clips[0])
        self.assertEqual(clips[1]["zoom"], 1.18)
        self.assertEqual(p["tracks"][2]["clips"][0]["text"], "This is the hook")
        self.assertEqual(validate(p), [])

    def test_keeps_existing_titles(self):
        p = talky()
        p["tracks"][2]["clips"] = [{"id": "t", "start": 0, "end": 1, "text": "Mine", "style": "hook", "y": 0.2}]
        quick_auto_edit(p)
        self.assertEqual([c["text"] for c in p["tracks"][2]["clips"]], ["Mine"])

    def test_validate_catches_bad_edits(self):
        p = copy.deepcopy(project())
        p["captionStyle"] = "gold"
        p["tracks"][0]["clips"][0]["out"] = 99
        p["tracks"][2]["clips"][0]["style"] = "nope"
        errs = validate(p)
        self.assertEqual(len(errs), 3, errs)


if __name__ == "__main__":
    unittest.main()
