"""Turn speech phrases and transcript words into a dead-air / filler cut list."""
from __future__ import annotations

import re

# Common hesitation sounds in English and Filipino speech. Only whole words that are
# nothing but a filler are cut; "ano" and "parang" are often real words, so they are
# opt-in through `extra_fillers`.
DEFAULT_FILLERS = {"uh", "um", "uhm", "umm", "erm", "ah", "eh", "hmm", "mm", "ahh", "uhh", "ehh"}


def _norm(word: str) -> str:
    return re.sub(r"[^\w]", "", word.lower())


def keep_ranges(
    phrases: list[tuple[float, float]],
    duration: float,
    *,
    pad: float = 0.08,
    max_gap: float = 0.35,
    lead_in: float = 0.0,
) -> list[tuple[float, float]]:
    """Ranges to keep: each speech phrase padded by `pad`, joined when the pause between
    them is at most `max_gap` seconds (short natural breaths stay in)."""
    out: list[list[float]] = []
    for a, b in sorted(phrases):
        a, b = max(0.0, a - pad), min(duration, b + pad)
        if out and a - out[-1][1] <= max_gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    if out and lead_in:
        out[0][0] = max(0.0, out[0][0] - lead_in)
    return [(round(a, 3), round(b, 3)) for a, b in out if b - a > 0.05]


def filler_cuts(segments: list[dict], extra_fillers: set[str] | None = None) -> list[tuple[float, float]]:
    fillers = DEFAULT_FILLERS | {_norm(f) for f in (extra_fillers or set())}
    return [
        (w["start"], w["end"])
        for seg in segments
        for w in seg.get("words", [])
        if _norm(w["text"]) in fillers
    ]


def subtract(keep: list[tuple[float, float]], remove: list[tuple[float, float]], min_len: float = 0.1):
    """Remove `remove` ranges from `keep` ranges."""
    result = []
    for a, b in keep:
        pieces = [(a, b)]
        for ra, rb in remove:
            nxt = []
            for pa, pb in pieces:
                if rb <= pa or ra >= pb:
                    nxt.append((pa, pb))
                    continue
                if ra > pa:
                    nxt.append((pa, ra))
                if rb < pb:
                    nxt.append((rb, pb))
            pieces = nxt
        result.extend((round(pa, 3), round(pb, 3)) for pa, pb in pieces if pb - pa >= min_len)
    return result


def remap_time(t: float, keep: list[tuple[float, float]]) -> float | None:
    """Map a source time to the edited timeline; None if `t` falls in a removed part."""
    acc = 0.0
    for a, b in keep:
        if a <= t <= b:
            return round(acc + (t - a), 3)
        acc += b - a
    return None


def remap_segments(segments: list[dict], keep: list[tuple[float, float]]) -> list[dict]:
    """Transcript on the edited timeline: drop removed words, shift the rest."""
    out = []
    for seg in segments:
        words = []
        for w in seg.get("words", []):
            mid = (w["start"] + w["end"]) / 2
            if remap_time(mid, keep) is None:
                continue
            s = remap_time(w["start"], keep)
            e = remap_time(w["end"], keep)
            m = remap_time(mid, keep)
            s = m - (mid - w["start"]) if s is None else s
            e = m + (w["end"] - mid) if e is None else e
            words.append({"text": w["text"], "start": round(s, 3), "end": round(e, 3)})
        if words:
            out.append({
                "id": len(out),
                "start": words[0]["start"],
                "end": words[-1]["end"],
                "text": " ".join(w["text"] for w in words),
                "words": words,
            })
    return out
