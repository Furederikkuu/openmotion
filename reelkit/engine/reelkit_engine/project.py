"""The ReelKit project file (project.json): a layered timeline the editor and the
renderer share.

Times are seconds. Track order is bottom to top: the first track is drawn first.

{
  "schema": 1, "name": "...",
  "canvas": {"width": 1080, "height": 1920, "fps": 30, "fit": "cover"},
  "source": {"file": "source.mp4", "duration": 61.2, "width": 1080, "height": 1920},
  "captionStyle": "clean",
  "tracks": [
    {"id": "main", "kind": "video", "name": "Main", "clips": [
        {"id": "v1", "start": 0, "in": 2.3, "out": 8.2}]},
    {"id": "captions", "kind": "captions", "name": "Captions", "clips": [
        {"id": "c1", "start": 0.1, "end": 1.5, "text": "...", "words": [{"text", "start", "end"}]}]},
    {"id": "titles", "kind": "text", "name": "Titles", "clips": [
        {"id": "t1", "start": 0, "end": 2.5, "text": "HOOK", "style": "hook", "y": 0.22}]}
  ]
}

Caption word times are relative to the timeline, like clip start/end.
"""
from __future__ import annotations

import uuid

SCHEMA = 1


def new_id(prefix: str) -> str:
    return f"{prefix}{uuid.uuid4().hex[:8]}"


def caption_cards(segments: list[dict], max_words: int = 4) -> list[dict]:
    cards = []
    for seg in segments:
        words = seg.get("words") or []
        for i in range(0, len(words), max_words):
            group = words[i : i + max_words]
            cards.append({
                "id": new_id("c"),
                "start": group[0]["start"],
                "end": group[-1]["end"],
                "text": " ".join(w["text"] for w in group),
                "words": [dict(w) for w in group],
            })
    # Close tiny gaps so captions don't flicker between cards.
    for a, b in zip(cards, cards[1:]):
        if 0 < b["start"] - a["end"] < 0.25:
            a["end"] = b["start"]
    return cards


def build_project(name: str, source: dict, edit: dict, *, max_words: int = 4) -> dict:
    clips, t = [], 0.0
    for a, b in edit["keep"]:
        clips.append({"id": new_id("v"), "start": round(t, 3), "in": a, "out": b})
        t += b - a
    width, height = source.get("width") or 1080, source.get("height") or 1920
    portrait = height >= width
    return {
        "schema": SCHEMA,
        "name": name,
        "canvas": {"width": 1080 if portrait else 1920, "height": 1920 if portrait else 1080, "fps": 30, "fit": "cover"},
        "source": {"file": source["file"], "duration": source["duration"], "width": width, "height": height},
        "captionStyle": "clean",
        "tracks": [
            {"id": "main", "kind": "video", "name": "Main", "clips": clips},
            {"id": "titles", "kind": "text", "name": "Titles", "clips": []},
            {"id": "captions", "kind": "captions", "name": "Captions", "clips": caption_cards(edit["segments"], max_words)},
        ],
    }


def timeline_duration(project: dict) -> float:
    end = 0.0
    for track in project["tracks"]:
        for c in track["clips"]:
            if track["kind"] == "video":
                end = max(end, c["start"] + c["out"] - c["in"])
            else:
                end = max(end, c["end"])
    return round(end, 3)
