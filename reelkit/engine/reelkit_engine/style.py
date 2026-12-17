"""Gather what Claude needs to copy a reference video's editing style.

  python -m reelkit_engine style REFERENCE.mp4 -o PROJECT_DIR/style

Writes:
- contact.jpg: 12 frames spread over the reference, in a 4x3 grid (pacing, framing, look)
- frames/shot_XX.jpg: a frame from early in each of the first 16 shots (caption and title detail)
- stats.json: duration, cut times, number of shots, average and shortest shot length
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from .media import probe, require_ffmpeg


def scene_cuts(path: Path, threshold: float = 0.3) -> list[float]:
    res = subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-i", str(path), "-vf", f"select='gt(scene,{threshold})',showinfo",
         "-an", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    return [round(float(m), 3) for m in re.findall(r"pts_time:([\d.]+)", res.stderr)]


def extract_style(reference: str | Path, out_dir: str | Path) -> dict:
    require_ffmpeg()
    ref = Path(reference).resolve()
    out = Path(out_dir).resolve()
    (out / "frames").mkdir(parents=True, exist_ok=True)
    meta = probe(ref)
    if not meta["hasVideo"]:
        raise ValueError("The reference has no video.")
    dur = meta["duration"]
    cuts = scene_cuts(ref)
    bounds = [0.0] + cuts + [dur]
    shots = [round(b - a, 3) for a, b in zip(bounds, bounds[1:]) if b - a > 0.05]

    subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(ref), "-vf",
         f"fps={12 / max(dur, 1):.5f},scale=270:-2,tile=4x3:padding=6:color=white", "-frames:v", "1",
         "-q:v", "3", str(out / "contact.jpg")],
        check=True,
    )
    for i, start in enumerate(bounds[:16]):
        if start >= dur - 0.05:
            break
        t = min(start + 0.4, dur - 0.05)
        subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(ref), "-frames:v", "1",
             "-vf", "scale=540:-2", "-q:v", "3", str(out / "frames" / f"shot_{i:02}.jpg")],
            check=True,
        )
    stats = {
        "reference": ref.name,
        "duration": round(dur, 3),
        "width": meta["width"],
        "height": meta["height"],
        "cuts": cuts,
        "shots": len(shots),
        "averageShot": round(sum(shots) / len(shots), 3) if shots else None,
        "shortestShot": min(shots) if shots else None,
        "cutsPerMinute": round(len(cuts) / dur * 60, 1) if dur else None,
    }
    (out / "stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    return stats
