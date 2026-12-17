import unittest

from reelkit_engine.render import ass_color, build_ass, timeline_segments


def project(**kw):
    p = {
        "schema": 1, "name": "t", "captionStyle": "lokal",
        "canvas": {"width": 1080, "height": 1920, "fps": 30, "fit": "cover"},
        "source": {"file": "s.mp4", "duration": 30, "width": 1080, "height": 1920},
        "tracks": [
            {"id": "main", "kind": "video", "name": "Main", "clips": [
                {"id": "a", "start": 0, "in": 2, "out": 4}, {"id": "b", "start": 3, "in": 10, "out": 11}]},
            {"id": "captions", "kind": "captions", "name": "Captions", "clips": [
                {"id": "c", "start": 0, "end": 1, "text": "hi there", "words": [
                    {"text": "hi", "start": 0, "end": 0.5}, {"text": "there", "start": 0.5, "end": 1}]}]},
            {"id": "titles", "kind": "text", "name": "Titles", "clips": [
                {"id": "t", "start": 0, "end": 2, "text": "Hook", "style": "lg-highlight", "y": 0.2}]},
        ],
    }
    p.update(kw)
    return p


class RenderTests(unittest.TestCase):
    def test_colors_are_bgr(self):
        self.assertEqual(ass_color("#0B0B0C"), "&H000C0B0B")

    def test_gaps_become_black(self):
        self.assertEqual(timeline_segments(project()), [{"in": 2, "out": 4}, {"gap": 1.0}, {"in": 10, "out": 11}])

    def test_one_event_per_word_with_highlight(self):
        ass = build_ass(project())
        lines = [l for l in ass.splitlines() if l.startswith("Dialogue") and ",Caption," in l]
        self.assertEqual(len(lines), 2)
        self.assertIn("\\h(HI)".replace("(HI)", "HI"), lines[0])
        self.assertIn("HOOK", ass)

    def test_no_yellow_in_lokal_styles(self):
        ass = build_ass(project())
        for yellow in ("01B3F5", "4DE1FF"):  # Crown Gold and the old clean highlight, in BGR
            self.assertNotIn(yellow, ass.upper())

    def test_hidden_tracks_are_skipped(self):
        p = project()
        p["tracks"][1]["hidden"] = True
        self.assertNotIn(",Caption,", build_ass(p).split("[Events]")[1])


if __name__ == "__main__":
    unittest.main()
