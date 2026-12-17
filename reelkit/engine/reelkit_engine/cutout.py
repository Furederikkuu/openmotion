"""Cut the person out of the background (MediaPipe selfie segmentation, local).

Writes two files into the project folder, on the source clip's own clock:

- mask.mp4: greyscale matte (white = person), used by the exporter to composite
  the person over "behind" text.
- person.webm: the person with transparency (VP9 alpha, half size) for the
  live preview in the editor.
"""
from __future__ import annotations

import subprocess
from fractions import Fraction
import urllib.request
from pathlib import Path

import numpy as np

from .media import probe, require_ffmpeg
from .models import models_dir

MODEL_URL = "https://storage.googleapis.com/mediapipe-models/image_segmenter/selfie_segmenter/float16/latest/selfie_segmenter.tflite"


def segmenter_model() -> Path:
    path = models_dir() / "selfie_segmenter.tflite"
    if not path.exists():
        print(f"Downloading {MODEL_URL}")
        tmp = path.with_suffix(".part")
        urllib.request.urlretrieve(MODEL_URL, tmp)
        tmp.replace(path)
    return path


def _box_blur(a: np.ndarray, r: int) -> np.ndarray:
    """Cheap separable blur used to feather the matte edge."""
    if r <= 0:
        return a
    k = 2 * r + 1
    pad = np.pad(a, r, mode="edge")
    c = np.cumsum(pad, axis=0, dtype=np.float32)
    c = np.vstack([np.zeros((1, c.shape[1]), np.float32), c])
    a = (c[k:] - c[:-k]) / k
    c = np.cumsum(a, axis=1, dtype=np.float32)
    c = np.hstack([np.zeros((c.shape[0], 1), np.float32), c])
    return (c[:, k:] - c[:, :-k]) / k


def make_cutout(source: str | Path, project_dir: str | Path, *, work_height: int = 640, smooth: float = 0.6,
                progress=None) -> dict:
    """Segment every frame of `source`. `smooth` (0..1) blends each matte with the
    previous one to stop edges flickering."""
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions
    from mediapipe.tasks.python.vision import ImageSegmenter, ImageSegmenterOptions, RunningMode

    require_ffmpeg()
    src = Path(source).resolve()
    pdir = Path(project_dir).resolve()
    meta = probe(src)
    if not meta["hasVideo"]:
        raise ValueError("This file has no video to cut out.")
    W0, H0 = meta["width"], meta["height"]
    h = min(work_height, H0) // 2 * 2
    w = int(round(W0 * h / H0)) // 2 * 2
    fps_out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate", "-of", "csv=p=0", str(src)],
        capture_output=True, text=True, check=True,
    ).stdout.strip() or "30"
    fps = float(Fraction(fps_out)) or 30.0
    frames_total = max(1, int(meta["duration"] * fps))

    reader = subprocess.Popen(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", str(src), "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE,
    )
    mask_path = pdir / "mask.mp4"
    writer = subprocess.Popen(
        ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{w}x{h}", "-r", fps_out,
         "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", str(mask_path)],
        stdin=subprocess.PIPE,
    )
    options = ImageSegmenterOptions(
        base_options=BaseOptions(model_asset_path=str(segmenter_model())),
        running_mode=RunningMode.VIDEO,
        output_confidence_masks=True,
        output_category_mask=False,
    )
    frame_bytes = w * h * 3
    prev = None
    n = 0
    assert reader.stdout is not None and writer.stdin is not None
    with ImageSegmenter.create_from_options(options) as seg:
        while True:
            buf = reader.stdout.read(frame_bytes)
            if len(buf) < frame_bytes:
                break
            frame = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame)
            res = seg.segment_for_video(image, int(n * 1000 / fps))
            conf = res.confidence_masks[0].numpy_view().astype(np.float32)
            if conf.shape != (h, w):
                conf = conf.reshape(conf.shape[0], conf.shape[1])
            if prev is not None:
                conf = smooth * prev + (1 - smooth) * conf if smooth else conf
            prev = conf
            # Firm up the matte, then soften its edge a little.
            matte = np.clip((conf - 0.35) / 0.3, 0, 1)
            matte = _box_blur(matte, max(1, h // 400))
            writer.stdin.write((matte * 255).astype(np.uint8).tobytes())
            n += 1
            if progress and n % 10 == 0:
                progress(min(0.85, 0.85 * n / frames_total))
    writer.stdin.close()
    reader.wait()
    if writer.wait() != 0:
        raise RuntimeError("Writing the mask video failed.")

    # Preview copy with transparency, half the canvas size to stay light.
    ph = min(960, H0) // 2 * 2
    pw = int(round(W0 * ph / H0)) // 2 * 2
    res = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), "-i", str(mask_path), "-filter_complex",
         f"[0:v]scale={pw}:{ph},format=rgba[c];[1:v]scale={pw}:{ph},format=gray[m];[c][m]alphamerge,format=yuva420p[o]",
         "-map", "[o]", "-an", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "1500k", "-deadline", "realtime",
         "-cpu-used", "8", "-row-mt", "1", "-auto-alt-ref", "0", str(pdir / "person.webm")],
        capture_output=True, text=True,
    )
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip())
    if progress:
        progress(1.0)
    return {"mask": mask_path.name, "preview": "person.webm", "frames": n}
