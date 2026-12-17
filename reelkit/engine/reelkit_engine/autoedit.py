"""Quick auto edit: a fast, offline first pass for talking-head reels.

It needs no AI service. It
- splits long video clips at sentence ends (and every few seconds otherwise),
- alternates normal and punched-in framing between those clips, the usual
  talking-head rhythm,
- adds a hook title from the first sentence when there is no title yet.

The Claude auto edit (agent.py) can then refine this, or start from scratch.
"""
from __future__ import annotations

import re

from .project import new_id

SENTENCE_END = re.compile(r"[.!?]['\")\]]*$")


def _words(project: dict) -> list[dict]:
    words = []
    for t in project["tracks"]:
        if t["kind"] == "captions":
            for c in t["clips"]:
                words.extend(c.get("words") or [])
    return sorted(words, key=lambda w: w["start"])


def _cut_points(words: list[dict], every: float) -> list[float]:
    """Sentence ends, plus a word boundary roughly every `every` seconds."""
    points, last = [], 0.0
    for i, w in enumerate(words[:-1]):
        gap_mid = round((w["end"] + words[i + 1]["start"]) / 2, 3)
        if SENTENCE_END.search(w["text"]) or gap_mid - last >= every:
            points.append(gap_mid)
            last = gap_mid
    return points


def quick_auto_edit(project: dict, *, punch: float = 1.18, every: float = 4.0, min_piece: float = 1.2,
                    hook: bool = True) -> dict:
    words = _words(project)
    cuts = _cut_points(words, every)
    splits = 0
    for track in project["tracks"]:
        if track["kind"] != "video":
            continue
        clips = []
        for c in sorted(track["clips"], key=lambda c: c["start"]):
            pieces = [c]
            for t in cuts:
                last = pieces[-1]
                end = last["start"] + last["out"] - last["in"]
                if last["start"] + min_piece <= t <= end - min_piece:
                    cut_src = round(last["in"] + (t - last["start"]), 3)
                    left = {**last, "out": cut_src}
                    right = {**last, "id": new_id("v"), "start": t, "in": cut_src}
                    pieces[-1:] = [left, right]
                    splits += 1
            clips.extend(pieces)
        for i, c in enumerate(clips):
            c.pop("zoom", None)
            c.pop("fx", None)
            c.pop("fy", None)
            if i % 2 == 1:
                c.update(zoom=punch, fx=0.5, fy=0.35)
        track["clips"] = clips

    added_hook = False
    if hook and words:
        titles = next((t for t in project["tracks"] if t["kind"] == "text" and t["id"] != "behind"), None)
        if titles is None:
            titles = {"id": "titles", "kind": "text", "name": "Titles", "clips": []}
            project["tracks"].append(titles)
        if not titles["clips"]:
            first = []
            for w in words:
                first.append(w)
                if SENTENCE_END.search(w["text"]) or len(first) >= 7:
                    break
            text = " ".join(w["text"] for w in first).rstrip(".!?,")
            style = "lg-highlight" if project.get("captionStyle") == "lokal" else "hook"
            titles["clips"].append({
                "id": new_id("t"), "start": 0.0, "end": round(max(2.0, min(3.0, first[-1]["end"] + 0.3)), 3),
                "text": text, "style": style, "y": 0.2,
            })
            added_hook = True
    return {"splits": splits, "punchIns": sum(1 for t in project["tracks"] if t["kind"] == "video"
                                              for c in t["clips"] if c.get("zoom")), "hookTitle": added_hook}


def validate(project: dict, styles: dict | None = None) -> list[str]:
    """Problems that would break the editor or the export; empty means fine."""
    from .render import load_styles

    styles = styles or load_styles()
    errs = []
    if project.get("schema") != 1:
        errs.append("schema must be 1")
    if project.get("captionStyle") not in styles["captions"]:
        errs.append(f"captionStyle must be one of {sorted(styles['captions'])}")
    ids = set()
    dur = project.get("source", {}).get("duration", 0)
    for t in project.get("tracks", []):
        kind = t.get("kind")
        if kind not in {"video", "captions", "text", "cutout"}:
            errs.append(f"track {t.get('id')}: unknown kind {kind}")
            continue
        for c in t.get("clips", []):
            where = f"track {t['id']} clip {c.get('id')}"
            if c.get("id") in ids:
                errs.append(f"{where}: duplicate id")
            ids.add(c.get("id"))
            if c.get("start", -1) < 0:
                errs.append(f"{where}: start must be >= 0")
            if kind == "video":
                if not (0 <= c.get("in", -1) < c.get("out", -1) <= dur + 0.05):
                    errs.append(f"{where}: need 0 <= in < out <= source duration ({dur})")
                if not 1 <= c.get("zoom", 1) <= 2:
                    errs.append(f"{where}: zoom must be between 1 and 2")
            elif kind in {"captions", "text"}:
                if not c.get("end", 0) > c.get("start", 0):
                    errs.append(f"{where}: end must be after start")
                if not str(c.get("text", "")).strip():
                    errs.append(f"{where}: empty text")
                if kind == "text" and c.get("style") not in styles["titles"]:
                    errs.append(f"{where}: style must be one of {sorted(styles['titles'])}")
                if kind == "text" and not 0 <= c.get("y", -1) <= 1:
                    errs.append(f"{where}: y must be 0..1")
                for w in c.get("words", []):
                    if not (c["start"] - 0.01 <= w["start"] <= w["end"] <= c["end"] + 0.01):
                        errs.append(f"{where}: word {w.get('text')!r} outside the caption's time")
                        break
    return errs
