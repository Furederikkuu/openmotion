"""Speech detection and transcription, fully local (sherpa-onnx + Whisper + Silero VAD).

Whisper's ONNX export used here has no token timestamps, so timing comes from the
voice-activity detector: each detected phrase gets exact start/end times, and words
inside a phrase are spread by their length. Phrases are short (the detector splits on
pauses of ~0.25 s), so word timing stays close enough for animated captions.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

from .media import SAMPLE_RATE
from .models import vad_model, whisper_model

MAX_CHUNK_SEC = 25.0  # Whisper reads at most 30 s at a time
# Fast Taglish runs above Whisper's default token budget per second of audio.
MAX_TOKENS_PER_SECOND = "20"
# Whisper's notes for non-speech: [Music], (singing), ♪ ... ♪, [musika] and similar.
NON_SPEECH = re.compile(r"[♪♫][^♪♫]*[♪♫]|\[[^\]]*\]|\([^)]*\)|\*[^*]*\*|[♪♫]+")
# Lines Whisper invents over music or noise. A phrase made only of these is dropped.
HALLUCINATIONS = (
    "thank you", "thank you very much", "thank you so much", "thanks for watching",
    "thank you for watching", "please subscribe", "subscribe", "like and subscribe",
    "i don't think you should watch video", "bye", "you",
)
_HALLU = re.compile(r"^(?:(?:%s)[\s.,!?]*)+$" % "|".join(re.escape(h) for h in HALLUCINATIONS))
# Words Whisper keeps getting wrong in Taglish car/motor talk: (pattern, replacement).
CORRECTIONS: list[tuple[str, str]] = [
    (r"ma-?dand[aeiou]?l", "ma-release"),
    (r"dand(?:il|el|le|ol)", "released"),
    (r"lo[ck]al garage", "Lokal Garage"),
    (r"assurance,? (?:piece|fees) of min[de]", "assurance, peace of mind"),
]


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
    return split_long(phrases, audio)


def split_long(phrases: list[Phrase], audio: np.ndarray, limit: float = MAX_CHUNK_SEC) -> list[Phrase]:
    """The detector can return phrases longer than Whisper's 30 s window (fast speech
    with no pauses); Whisper silently drops the rest. Split those at the quietest
    moment near each limit."""
    out: list[Phrase] = []
    win = int(0.05 * SAMPLE_RATE)
    for ph in phrases:
        start = ph.start
        while ph.end - start > limit:
            # Look for the quietest 50 ms between 60% and 100% of the limit.
            a = int((start + 0.6 * limit) * SAMPLE_RATE)
            b = int((start + limit) * SAMPLE_RATE)
            seg = audio[a:b]
            if len(seg) >= win:
                n = len(seg) // win
                energy = (seg[: n * win].reshape(n, win) ** 2).mean(axis=1)
                cut = (a + int(np.argmin(energy)) * win + win // 2) / SAMPLE_RATE
            else:
                cut = start + limit
            out.append(Phrase(start, cut))
            start = cut
        out.append(Phrase(start, ph.end))
    return out


def whisper_language(choice: str) -> str:
    """ReelKit's language choices map to Whisper's: Tagalog and Taglish both use `tl`
    (Whisper's Tagalog mode keeps English words); the difference is in proofreading."""
    return {"taglish": "tl", "tagalog": "tl", "fil": "tl"}.get(choice, choice)


def clean_text(text: str) -> str:
    """Drop music/singing notes and stray spacing from Whisper output."""
    text = NON_SPEECH.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip(" -")


def is_hallucination(text: str) -> bool:
    return bool(_HALLU.match(text.lower().strip()))


def load_corrections(path) -> list[tuple[str, str]]:
    """Read extra fixes from a text file, one per line: `wrong = right`.
    Lines starting with # are notes. Matching ignores case and whole words only."""
    out: list[tuple[str, str]] = []
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return out
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        wrong, right = (x.strip() for x in line.split("=", 1))
        if wrong:
            out.append((re.escape(wrong), right))
    return out


def apply_corrections(text: str, corrections: list[tuple[str, str]]) -> str:
    def fix(right):
        def sub(m):
            w = m.group(0)
            return right[:1].upper() + right[1:] if w[:1].isupper() and right[:1].islower() else right
        return sub

    for pattern, right in corrections:
        text = re.sub(r"(?<![\w-])" + pattern + r"(?![\w-])", fix(right), text, flags=re.IGNORECASE)
    return text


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

    def transcribe(self, audio: np.ndarray, phrases: list[Phrase], progress=None,
                   corrections: list[tuple[str, str]] | None = None) -> list[dict]:
        fixes = CORRECTIONS + list(corrections or [])
        segments = []
        for n, ph in enumerate(phrases):
            a, b = int(ph.start * SAMPLE_RATE), int(ph.end * SAMPLE_RATE)
            stream = self.recognizer.create_stream()
            if hasattr(stream, "set_option"):
                stream.set_option("max_tokens_per_second", MAX_TOKENS_PER_SECOND)
            stream.accept_waveform(SAMPLE_RATE, audio[a:b])
            self.recognizer.decode_stream(stream)
            text = clean_text(stream.result.text)
            if is_hallucination(text):
                text = ""
            text = apply_corrections(text, fixes)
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
