"""Locate and download the local speech models (all free, from GitHub releases)."""
from __future__ import annotations

import os
import tarfile
import urllib.request
from pathlib import Path

RELEASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models"
WHISPER_SIZES = ("tiny", "base", "small", "medium", "large-v3", "turbo")


def models_dir() -> Path:
    root = os.environ.get("REELKIT_MODELS")
    path = Path(root) if root else Path.home() / ".reelkit" / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _download(url: str, dest: Path) -> None:
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"Downloading {url}")
    with urllib.request.urlopen(url) as resp, open(tmp, "wb") as fh:
        while chunk := resp.read(1 << 20):
            fh.write(chunk)
    tmp.replace(dest)


def vad_model() -> Path:
    path = models_dir() / "silero_vad.onnx"
    if not path.exists():
        _download(f"{RELEASE}/silero_vad.onnx", path)
    return path


def whisper_model(size: str = "medium") -> dict[str, Path]:
    if size not in WHISPER_SIZES:
        raise ValueError(f"Unknown Whisper size {size!r}; choose one of {', '.join(WHISPER_SIZES)}")
    folder = models_dir() / f"sherpa-onnx-whisper-{size}"
    if not folder.exists():
        archive = models_dir() / f"sherpa-onnx-whisper-{size}.tar.bz2"
        if not archive.exists():
            _download(f"{RELEASE}/{archive.name}", archive)
        with tarfile.open(archive, "r:bz2") as tar:
            tar.extractall(models_dir(), filter="data")
        archive.unlink()

    def pick(kind: str) -> Path:
        for name in (f"{size}-{kind}.int8.onnx", f"{size}-{kind}.onnx"):
            if (folder / name).exists():
                return folder / name
        raise FileNotFoundError(f"No {kind} model in {folder}")

    return {"encoder": pick("encoder"), "decoder": pick("decoder"), "tokens": folder / f"{size}-tokens.txt"}
