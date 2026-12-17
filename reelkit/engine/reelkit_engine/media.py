"""FFmpeg helpers: decode audio, probe duration, render cut lists."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16_000


def require_ffmpeg() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            raise RuntimeError(f"{tool} was not found. Install FFmpeg and make sure it is on PATH.")


_FFMPEG_MAJOR: int | None = None


def ffmpeg_major() -> int:
    global _FFMPEG_MAJOR
    if _FFMPEG_MAJOR is None:
        out = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True).stdout
        m = re.search(r"ffmpeg version n?(\d+)", out)
        _FFMPEG_MAJOR = int(m.group(1)) if m else 7
    return _FFMPEG_MAJOR


def filter_script_args(path: str | Path) -> list[str]:
    """Read a filter graph from a file. FFmpeg 7+ spells this `-/filter_complex FILE`
    and newer versions removed the old `-filter_complex_script` option."""
    if ffmpeg_major() >= 7:
        return ["-/filter_complex", str(path)]
    return ["-filter_complex_script", str(path)]


def load_audio(path: str | Path, sample_rate: int = SAMPLE_RATE) -> np.ndarray:
    """Decode any media file to mono float32 PCM at `sample_rate`."""
    require_ffmpeg()
    cmd = [
        "ffmpeg", "-nostdin", "-v", "error", "-i", str(path),
        "-vn", "-ac", "1", "-ar", str(sample_rate), "-f", "f32le", "-",
    ]
    out = subprocess.run(cmd, capture_output=True, check=False)
    if out.returncode != 0:
        raise RuntimeError(f"ffmpeg could not read {path}: {out.stderr.decode(errors='replace').strip()}")
    return np.frombuffer(out.stdout, dtype=np.float32).copy()


def probe(path: str | Path) -> dict:
    require_ffmpeg()
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True, check=True,
    )
    info = json.loads(out.stdout)
    video = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    audio = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), None)
    return {
        "duration": float(info["format"].get("duration", 0.0)),
        "hasVideo": video is not None,
        "hasAudio": audio is not None,
        "width": int(video["width"]) if video else None,
        "height": int(video["height"]) if video else None,
    }


def render_keep_ranges(src: str | Path, keep: list[tuple[float, float]], dst: str | Path) -> None:
    """Write `dst` containing only the `keep` ranges of `src`, joined in order.

    Uses trim/atrim + concat so cuts are frame accurate (re-encodes once).
    """
    require_ffmpeg()
    if not keep:
        raise ValueError("Nothing to keep: the cut list is empty.")
    meta = probe(src)
    parts, labels = [], []
    for i, (a, b) in enumerate(keep):
        if meta["hasVideo"]:
            parts.append(f"[0:v]trim=start={a:.3f}:end={b:.3f},setpts=PTS-STARTPTS[v{i}]")
        if meta["hasAudio"]:
            parts.append(f"[0:a]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS[a{i}]")
        labels.append((f"[v{i}]" if meta["hasVideo"] else "") + (f"[a{i}]" if meta["hasAudio"] else ""))
    v, a = int(meta["hasVideo"]), int(meta["hasAudio"])
    outs = ("[vout]" if v else "") + ("[aout]" if a else "")
    graph = ";".join(parts) + ";" + "".join(labels) + f"concat=n={len(keep)}:v={v}:a={a}{outs}"
    # Long filter graphs can exceed the Windows command-line limit, so pass it as a file.
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
        fh.write(graph)
        graph_file = fh.name
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src), *filter_script_args(graph_file)]
    if v:
        cmd += ["-map", "[vout]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p"]
    if a:
        cmd += ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"]
    cmd += ["-movflags", "+faststart", str(dst)]
    try:
        res = subprocess.run(cmd, capture_output=True, check=False)
        if res.returncode != 0:
            raise RuntimeError(res.stderr.decode(errors="replace").strip())
    finally:
        Path(graph_file).unlink(missing_ok=True)
