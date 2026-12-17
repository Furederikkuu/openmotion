"""Speech detection and transcription, fully local (sherpa-onnx + Whisper + Silero VAD).

Whisper's ONNX export used here has no token timestamps, so timing comes from the
voice-activity detector: each detected phrase gets exact start/end times, and words
inside a phrase are spread by their length. Phrases are short (the detector splits on
pauses of ~0.25 s), so word timing stays close enough for animated captions.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .media import SAMPLE_RATE
from .models import vad_model, whisper_model

MAX_CHUNK_SEC = 28.0  # Whisper reads at most 30 s at a time


@dataclass
class Phrase:
    start: float
    end: float


def detect_speech(
    audio: np.ndarray,
    *,
    threshold: float = 0.5,
    min_silence: float = 0.25,
    min_speech: float = 0.15,
) -> list[Phrase]:
    """Return speech phrases (seconds) found by Silero VAD."""
    import sherpa_onnx

    cfg = sherpa_onnx.VadModelConfig()
    cfg.silero_vad.model = str(vad_model())
    cfg.silero_vad.threshold = threshold
    cfg.silero_vad.min_silence_duration = min_silence
    cfg.silero_vad.min_speech_duration = min_speech
    cfg.silero_vad.max_speech_duration = MAX_CHUNK_SEC
    cfg.sample_rate = SAMPLE_RATE
    window = cfg.silero_vad.window_size
    vad = sherpa_onnx.VoiceActivityDetector(cfg, buffer_size_in_seconds=60)

    phrases: list[Phrase] = []

    def drain() -> None:
        while not vad.empty():
            seg = vad.front
            start = seg.start / SAMPLE_RATE
            phrases.append(Phrase(start, start + len(seg.samples) / SAMPLE_RATE))
            vad.pop()

    for i in range(0, len(audio), window):
        chunk = audio[i : i + window]
        if len(chunk) < window:
            chunk = np.pad(chunk, (0, window - len(chunk)))
        vad.accept_waveform(chunk)
        drain()
    vad.flush()
    drain()
    return phrases


def _spread_words(text: str, start: float, end: float) -> list[dict]:
    words = text.split()
    if not words:
        return []
    weights = [max(len(w.strip(".,!?;:\"'")), 1) + 1 for w in words]
    total = sum(weights)
    out, t = [], start
    for w, wt in zip(words, weights):
        dur = (end - start) * wt / total
        out.append({"text": w, "start": round(t, 3), "end": round(t + dur, 3)})
        t += dur
    return out


class Transcriber:
    def __init__(self, size: str = "medium", language: str = "tl", threads: int = 4):
        import sherpa_onnx

        paths = whisper_model(size)
        self.language = language
        self.recognizer = sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=str(paths["encoder"]),
            decoder=str(paths["decoder"]),
            tokens=str(paths["tokens"]),
            language=language,
            task="transcribe",
            num_threads=threads,
        )

    def transcribe(self, audio: np.ndarray, phrases: list[Phrase], progress=None) -> list[dict]:
        segments = []
        for n, ph in enumerate(phrases):
            a, b = int(ph.start * SAMPLE_RATE), int(ph.end * SAMPLE_RATE)
            stream = self.recognizer.create_stream()
            stream.accept_waveform(SAMPLE_RATE, audio[a:b])
            self.recognizer.decode_stream(stream)
            text = stream.result.text.strip()
            if progress:
                progress(n + 1, len(phrases), text)
            if not text:
                continue
            segments.append({
                "id": len(segments),
                "start": round(ph.start, 3),
                "end": round(ph.end, 3),
                "text": text,
                "words": _spread_words(text, ph.start, ph.end),
            })
        return segments
