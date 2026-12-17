import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

try:
    from fastapi.testclient import TestClient
except ImportError:  # the engine's requirements include fastapi; skip if missing
    TestClient = None

from reelkit_engine import server
from reelkit_engine.speech import Phrase


def wait(client, job_id):
    for _ in range(200):
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["state"] != "running":
            return job
        time.sleep(0.02)
    raise AssertionError("job did not finish")


@unittest.skipIf(TestClient is None, "fastapi not installed")
class ServerJobTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.client = TestClient(server.create_app(self.dir))

    def tearDown(self):
        self.tmp.cleanup()

    def import_clip(self, lang):
        seen = {}

        class FakeTranscriber:
            def __init__(self, size, language):
                seen["language"] = language

            def transcribe(self, audio, phrases, progress=None, corrections=None):
                return [{"id": 0, "start": 0.0, "end": 1.0, "text": "Let's go",
                         "words": [{"text": "Let's", "start": 0.0, "end": 0.5}, {"text": "go", "start": 0.5, "end": 1.0}]}]

        meta = {"duration": 2.0, "width": 1080, "height": 1920, "fps": 30.0, "hasAudio": True}
        with mock.patch.object(server, "probe", return_value=meta), \
                mock.patch.object(server, "load_audio", return_value=np.zeros(32000, np.float32)), \
                mock.patch("reelkit_engine.speech.detect_speech", return_value=[Phrase(0.0, 1.0)]), \
                mock.patch("reelkit_engine.speech.Transcriber", FakeTranscriber):
            res = self.client.post("/api/projects", files={"file": ("clip.mp4", b"x", "video/mp4")},
                                   data={"lang": lang, "size": "turbo"}).json()
            job = wait(self.client, res["job"])
        return res["id"], job, seen

    def test_taglish_import_uses_whisper_tagalog(self):
        pid, job, seen = self.import_clip("taglish")
        self.assertEqual(job["state"], "done", job)
        self.assertEqual(seen["language"], "tl")
        self.assertTrue((self.dir / "vocabulary.txt").exists())
        self.assertTrue((self.dir / "corrections.txt").exists())

    def test_cutout_job_finishes(self):
        pid, job, _ = self.import_clip("en")
        with mock.patch("reelkit_engine.cutout.make_cutout", return_value=None):
            res = self.client.post(f"/api/projects/{pid}/cutout").json()
            job = wait(self.client, res["job"])
        self.assertEqual(job["state"], "done", job)


if __name__ == "__main__":
    unittest.main()
