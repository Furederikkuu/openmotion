"""Export a ReelKit project to MP4.

Video and audio come from the Main track clips (gaps become black and silence),
scaled to the canvas. Captions and titles are drawn by libass from an .ass file built
from the same styles.json the editor previews with. Audio is normalised to -14 LUFS,
the usual target for Reels and TikTok.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from .media import filter_script_args, probe, require_ffmpeg

REELKIT = Path(__file__).resolve().parents[2]
STYLES_JSON = REELKIT / "web" / "src" / "styles.json"
FONTS_DIR = REELKIT / "web" / "public" / "fonts"

# Static font instances shipped in web/public/fonts, by (family, weight).
FONT_FACES = {
    ("Manrope", 400): ("Manrope", False),
    ("Manrope", 500): ("Manrope Medium", False),
    ("Manrope", 600): ("Manrope", True),
    ("Manrope", 700): ("Manrope", True),
    ("Manrope", 800): ("Manrope ExtraBold", False),
}


# libass sizes text so ascent+descent equals the font size, while CSS sizes the em
# square. Multiply by (winAscent + winDescent) / unitsPerEm so the export matches.
FONT_SIZE_FACTOR = {"Manrope": 1.366, "Archivo Black": 1.347, "DM Serif Display": 1.371}


def load_styles() -> dict:
    data = json.loads(STYLES_JSON.read_text(encoding="utf-8"))
    return {"captions": {s["id"]: s for s in data["captions"]}, "titles": {s["id"]: s for s in data["titles"]}}


def ass_color(hex_color: str | None, alpha: int = 0) -> str:
    if not hex_color or hex_color == "transparent":
        return "&HFF000000"
    h = hex_color.lstrip("#")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def face(font: str, weight: int) -> tuple[str, bool]:
    if (font, weight) in FONT_FACES:
        return FONT_FACES[(font, weight)]
    return font, weight >= 600


def ass_time(t: float) -> str:
    cs = max(0, int(round(t * 100)))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"


def ass_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "(").replace("}", ")").replace("\n", "\\N")


def _style_line(name: str, look: dict, W: int, H: int) -> str:
    scale = W / 1080
    px = look["size"] * H
    fontname, bold = face(look["font"], look["weight"])
    if look.get("box"):
        border_style, outline_col, outline = 3, ass_color(look["box"]), round(0.16 * px, 1)
    else:
        border_style, outline_col = 1, ass_color(look.get("outline"))
        outline = round(look.get("outlineWidth", 0) * scale / 2, 1) if look.get("outline") != "transparent" else 0
    spacing = round(look.get("letterSpacing", 0) * px, 1)
    margin = int(0.06 * W)
    # Name, Fontname, Fontsize, Primary, Secondary, Outline, Back, Bold, Italic, Underline,
    # StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment,
    # MarginL, MarginR, MarginV, Encoding
    return (
        f"Style: {name},{fontname},{round(px * FONT_SIZE_FACTOR.get(look['font'], 1.0), 1)},{ass_color(look['color'])},&H000000FF,{outline_col},"
        f"{outline_col},{-1 if bold else 0},0,0,0,100,100,{spacing},0,{border_style},{outline},0,5,"
        f"{margin},{margin},0,1"
    )


def cutout_index(project: dict, project_dir: Path | None = None) -> int | None:
    """Index of the visible cut-out track, if the person matte exists."""
    for i, t in enumerate(project["tracks"]):
        if t["kind"] == "cutout" and not t.get("hidden"):
            if project_dir is None or (Path(project_dir) / "mask.mp4").exists():
                return i
    return None


def build_ass(project: dict, styles: dict | None = None, tracks: set[int] | None = None) -> str:
    """ASS overlay for the caption/title tracks; `tracks` limits it to those indexes."""
    styles = styles or load_styles()
    W, H = project["canvas"]["width"], project["canvas"]["height"]
    cap = styles["captions"].get(project.get("captionStyle"), next(iter(styles["captions"].values())))
    style_lines = [_style_line("Caption", cap, W, H)]
    used_titles = {}
    events = []

    for track_index, track in enumerate(project["tracks"]):
        if track.get("hidden") or (tracks is not None and track_index not in tracks):
            continue
        layer = track_index
        if track["kind"] == "text":
            for c in track["clips"]:
                look = styles["titles"].get(c["style"]) or next(iter(styles["titles"].values()))
                sname = f"T_{re.sub(r'[^A-Za-z0-9]', '_', look['id'])}"
                if sname not in used_titles:
                    used_titles[sname] = _style_line(sname, look, W, H)
                text = c["text"].upper() if look["uppercase"] else c["text"]
                pos = f"{{\\an5\\pos({W // 2},{int(c['y'] * H)})}}"
                events.append((layer, c["start"], c["end"], sname, pos + ass_escape(text)))
        elif track["kind"] == "captions":
            pos = f"{{\\an5\\pos({W // 2},{int(cap['y'] * H)})}}"
            for c in track["clips"]:
                words = c.get("words") or [{"text": c["text"], "start": c["start"], "end": c["end"]}]
                texts = [w["text"].upper() if cap["uppercase"] else w["text"] for w in words]
                # One event per spoken word so the current word can be highlighted.
                bounds = [c["start"]] + [w["start"] for w in words[1:]] + [c["end"]]
                if words[0]["start"] > c["start"] + 0.02:
                    events.append((layer, c["start"], words[0]["start"], "Caption", pos + ass_escape(" ".join(texts))))
                    bounds[0] = words[0]["start"]
                for i in range(len(words)):
                    a, b = bounds[i], bounds[i + 1]
                    if b - a < 0.01:
                        continue
                    parts = []
                    for j, t in enumerate(texts):
                        if j == i:
                            fname, fbold = face(cap["font"], cap.get("activeWeight", cap["weight"]))
                            tags = f"\\1c{ass_color(cap['active'])}\\fn{fname}\\b{1 if fbold else 0}"
                            if cap.get("activeBox"):
                                tags += f"\\3c{ass_color(cap['activeBox'])}"
                            parts.append(f"{{{tags}}}\\h{ass_escape(t)}\\h{{\\r}}")
                        else:
                            parts.append(ass_escape(t))
                    events.append((layer, a, b, "Caption", pos + " ".join(parts)))

    header = "\n".join([
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {W}",
        f"PlayResY: {H}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding",
        *style_lines,
        *used_titles.values(),
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ])
    body = [
        f"Dialogue: {layer},{ass_time(a)},{ass_time(b)},{style},,0,0,0,,{text}"
        for layer, a, b, style, text in sorted(events, key=lambda e: (e[1], e[0]))
    ]
    return header + "\n" + "\n".join(body) + "\n"


def timeline_segments(project: dict) -> list[dict]:
    """Main-track clips in order, with black/silent gaps between them."""
    clips = []
    for track in project["tracks"]:
        if track["kind"] == "video" and not track.get("hidden"):
            clips.extend(track["clips"])
    clips.sort(key=lambda c: c["start"])
    segs, t = [], 0.0
    for c in clips:
        start = max(c["start"], t)
        skip = start - c["start"]  # overlap with the previous clip is trimmed off
        if c["out"] - c["in"] - skip <= 0.02:
            continue
        if start - t > 0.02:
            segs.append({"gap": round(start - t, 3)})
        seg = {"in": round(c["in"] + skip, 3), "out": c["out"]}
        if c.get("zoom", 1) and abs(c.get("zoom", 1) - 1) > 1e-3:
            seg.update(zoom=c["zoom"], fx=c.get("fx", 0.5), fy=c.get("fy", 0.35))
        segs.append(seg)
        t = start + c["out"] - c["in"] - skip
    end = max([t] + [c["end"] for tr in project["tracks"] if tr["kind"] != "video" and not tr.get("hidden") for c in tr["clips"]])
    if end - t > 0.02:
        segs.append({"gap": round(end - t, 3)})
    return segs


def render_project(project_dir: str | Path, out: str | Path | None = None, progress=None) -> Path:
    require_ffmpeg()
    pdir = Path(project_dir).resolve()
    project = json.loads((pdir / "project.json").read_text(encoding="utf-8"))
    src = pdir / project["source"]["file"]
    meta = probe(src)
    W, H, fps = project["canvas"]["width"], project["canvas"]["height"], project["canvas"].get("fps", 30)
    fit = project["canvas"].get("fit", "cover")
    segs = timeline_segments(project)
    if not segs:
        raise ValueError("The timeline is empty.")
    total = sum(s.get("gap") or (s["out"] - s["in"]) for s in segs)

    # Work inside the project folder with relative names; this avoids the escaping
    # rules for Windows drive letters in FFmpeg filter arguments.
    cut_i = cutout_index(project, pdir)
    n_tracks = len(project["tracks"])
    if cut_i is None:
        (pdir / "export.ass").write_text(build_ass(project), encoding="utf-8")
    else:
        (pdir / "export-behind.ass").write_text(build_ass(project, tracks=set(range(cut_i))), encoding="utf-8")
        (pdir / "export.ass").write_text(build_ass(project, tracks=set(range(cut_i + 1, n_tracks))), encoding="utf-8")
    fonts = pdir / ".fonts"
    fonts.mkdir(exist_ok=True)
    for f in FONTS_DIR.glob("*.ttf"):
        if not (fonts / f.name).exists():
            shutil.copyfile(f, fonts / f.name)

    if fit == "cover":
        fitv = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
    else:
        fitv = f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2"
    norm_a = "aformat=sample_rates=48000:channel_layouts=stereo"
    def punch(s: dict) -> str:
        z = s.get("zoom")
        if not z:
            return ""
        zw, zh = int(round(W * z / 2)) * 2, int(round(H * z / 2)) * 2
        return f",scale={zw}:{zh},crop={W}:{H}:{(zw - W) * s['fx']:.1f}:{(zh - H) * s['fy']:.1f}"

    parts, labels = [], []
    for i, s in enumerate(segs):
        if "gap" in s:
            parts.append(f"color=c=black:s={W}x{H}:r={fps}:d={s['gap']},setsar=1,format=yuv420p[v{i}]")
            parts.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{s['gap']}[a{i}]")
            if cut_i is not None:
                parts.append(f"color=c=black:s={W}x{H}:r={fps}:d={s['gap']},setsar=1,format=gray[m{i}]")
        else:
            if meta["hasVideo"]:
                parts.append(f"[0:v]trim=start={s['in']}:end={s['out']},setpts=PTS-STARTPTS,{fitv}{punch(s)},fps={fps},setsar=1,format=yuv420p[v{i}]")
            else:
                parts.append(f"color=c=black:s={W}x{H}:r={fps}:d={s['out'] - s['in']:.3f},setsar=1,format=yuv420p[v{i}]")
            if cut_i is not None:
                parts.append(f"[1:v]trim=start={s['in']}:end={s['out']},setpts=PTS-STARTPTS,{fitv}{punch(s)},fps={fps},setsar=1,format=gray[m{i}]")
            if meta["hasAudio"]:
                parts.append(f"[0:a]atrim=start={s['in']}:end={s['out']},asetpts=PTS-STARTPTS,{norm_a}[a{i}]")
            else:
                parts.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{s['out'] - s['in']:.3f}[a{i}]")
        labels.append(f"[v{i}][a{i}]")
    parts.append("".join(labels) + f"concat=n={len(segs)}:v=1:a=1[vc][ac]")
    if cut_i is None:
        parts.append("[vc]subtitles=filename=export.ass:fontsdir=.fonts[vout]")
    else:
        # Text "behind" the person: draw it on the frame, then lay the cut-out person on top.
        parts.append("".join(f"[m{i}]" for i in range(len(segs))) + f"concat=n={len(segs)}:v=1:a=0[mc]")
        parts.append("[vc]split[vbase][vfg]")
        parts.append("[vbase]subtitles=filename=export-behind.ass:fontsdir=.fonts[vbehind]")
        parts.append("[vfg]format=rgba[vfga];[vfga][mc]alphamerge[vperson]")
        parts.append("[vbehind][vperson]overlay=format=auto,format=yuv420p[vlay]")
        parts.append("[vlay]subtitles=filename=export.ass:fontsdir=.fonts[vout]")
    parts.append("[ac]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[aout]")
    (pdir / "export.filter.txt").write_text(";\n".join(parts), encoding="utf-8")

    out = Path(out).resolve() if out else pdir / "export.mp4"
    cmd = [
        "ffmpeg", "-nostdin", "-v", "error", "-y", "-i", src.name,
        *(["-i", "mask.mp4"] if cut_i is not None else []),
        *filter_script_args("export.filter.txt"),
        "-map", "[vout]", "-map", "[aout]", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
        "-profile:v", "high", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
        "-progress", "pipe:1", str(out),
    ]
    proc = subprocess.Popen(cmd, cwd=pdir, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    assert proc.stdout is not None
    for line in proc.stdout:
        if line.startswith("out_time_us=") and progress and total > 0:
            try:
                progress(min(1.0, int(line.split("=")[1]) / 1e6 / total))
            except ValueError:
                pass
    err = proc.stderr.read() if proc.stderr else ""
    if proc.wait() != 0:
        raise RuntimeError(err.strip() or "ffmpeg failed")
    return out
