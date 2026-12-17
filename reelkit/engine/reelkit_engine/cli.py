"""ReelKit engine command line.

  python -m reelkit_engine transcribe INPUT -p PROJECT_DIR [--model turbo] [--language tl]
  python -m reelkit_engine cut PROJECT_DIR [--max-gap 0.35] [--pad 0.08] [--filler ano ...]
  python -m reelkit_engine render PROJECT_DIR [-o out.mp4]
  python -m reelkit_engine srt PROJECT_DIR [--edited] [-o captions.srt]
  python -m reelkit_engine autocut INPUT -p PROJECT_DIR   (all of the above in one go)
  python -m reelkit_engine export PROJECT_DIR [-o out.mp4]  (render the edited project)
  python -m reelkit_engine serve [--port 4220]            (open the editor)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import cuts
from .media import load_audio, probe, render_keep_ranges

SCHEMA = 1


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def cmd_transcribe(args) -> Path:
    from .server import default_projects_dir
    from .speech import Transcriber, detect_speech, load_corrections, whisper_language

    src = Path(args.input).resolve()
    proj = Path(args.project).resolve()
    meta = probe(src)
    if not meta["hasAudio"]:
        sys.exit(f"{src} has no audio track to transcribe.")
    print(f"Reading audio from {src.name} ({meta['duration']:.1f}s)")
    audio = load_audio(src)
    phrases = detect_speech(audio, min_silence=args.min_silence)
    print(f"Found {len(phrases)} speech phrases. Transcribing with Whisper {args.model} ({args.language})")
    t0 = time.time()
    tr = Transcriber(args.model, whisper_language(args.language), args.threads)

    def progress(i, n, text):
        print(f"  [{i}/{n}] {text}")

    segments = tr.transcribe(audio, phrases, progress, load_corrections(default_projects_dir() / "corrections.txt"))
    if getattr(args, "proofread", False):
        from .proofread import load_vocabulary, proofread_segments

        try:
            segments, changed = proofread_segments(segments, args.language,
                                                   load_vocabulary(default_projects_dir() / "vocabulary.txt"))
            print(f"Claude fixed {changed} line(s)")
        except Exception as exc:  # keep Whisper's captions
            print(f"Proofreading skipped: {exc}")
    print(f"Transcribed in {time.time() - t0:.0f}s")
    _write(proj / "source.json", {"schema": SCHEMA, "path": str(src), **meta})
    _write(proj / "transcript.json", {
        "schema": SCHEMA,
        "language": args.language,
        "model": f"whisper-{args.model}",
        "timing": "phrase-vad; word times estimated within each phrase",
        "phrases": [[round(p.start, 3), round(p.end, 3)] for p in phrases],
        "segments": segments,
    })
    print(f"Saved {proj / 'transcript.json'}")
    return proj


def cmd_cut(args) -> None:
    proj = Path(args.project).resolve()
    source = _read(proj / "source.json")
    tr = _read(proj / "transcript.json")
    keep = cuts.keep_ranges(
        [tuple(p) for p in tr["phrases"]], source["duration"], pad=args.pad, max_gap=args.max_gap
    )
    removed_fillers = []
    if not args.keep_fillers:
        removed_fillers = cuts.filler_cuts(tr["segments"], set(args.filler or []))
        keep = cuts.subtract(keep, removed_fillers)
    edited = cuts.remap_segments(tr["segments"], keep)
    new_len = sum(b - a for a, b in keep)
    _write(proj / "edit.json", {
        "schema": SCHEMA,
        "settings": {"pad": args.pad, "maxGap": args.max_gap, "fillers": not args.keep_fillers},
        "keep": [[a, b] for a, b in keep],
        "removedFillers": [[a, b] for a, b in removed_fillers],
        "sourceDuration": source["duration"],
        "editedDuration": round(new_len, 3),
        "segments": edited,
    })
    saved = source["duration"] - new_len
    print(f"Kept {len(keep)} pieces: {source['duration']:.1f}s -> {new_len:.1f}s "
          f"(removed {saved:.1f}s of dead air, {len(removed_fillers)} filler words)")


def cmd_render(args) -> None:
    proj = Path(args.project).resolve()
    source = _read(proj / "source.json")
    edit = _read(proj / "edit.json")
    out = Path(args.output) if args.output else proj / "cut.mp4"
    print(f"Rendering {len(edit['keep'])} pieces to {out}")
    render_keep_ranges(source["path"], [tuple(k) for k in edit["keep"]], out)
    print(f"Saved {out}")


def _ts(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def captions_srt(segments: list[dict], max_words: int = 4) -> str:
    """Short caption cards (reel style): at most `max_words` words each."""
    cards = []
    for seg in segments:
        words = seg["words"]
        for i in range(0, len(words), max_words):
            group = words[i : i + max_words]
            cards.append((group[0]["start"], group[-1]["end"], " ".join(w["text"] for w in group)))
    return "\n".join(f"{n}\n{_ts(a)} --> {_ts(b)}\n{text}\n" for n, (a, b, text) in enumerate(cards, 1))


def cmd_srt(args) -> None:
    proj = Path(args.project).resolve()
    segments = _read(proj / "edit.json")["segments"] if args.edited else _read(proj / "transcript.json")["segments"]
    out = Path(args.output) if args.output else proj / ("captions-edited.srt" if args.edited else "captions.srt")
    out.write_text(captions_srt(segments, args.max_words), encoding="utf-8")
    print(f"Saved {out}")


def cmd_autocut(args) -> None:
    cmd_transcribe(args)
    cmd_cut(args)
    args.output = None
    cmd_render(args)
    args.edited = True
    cmd_srt(args)


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="reelkit-engine", description="ReelKit local transcription and dead-air cutting")
    sub = p.add_subparsers(dest="cmd", required=True)

    def transcribe_opts(sp):
        sp.add_argument("input")
        sp.add_argument("-p", "--project", required=True, help="project folder to write into")
        sp.add_argument("--model", default="turbo", help="Whisper size: tiny, base, small, medium, large-v3, turbo (default)")
        sp.add_argument("--language", default="taglish", help="taglish (default), tl (Tagalog only) or en")
        sp.add_argument("--proofread", action="store_true", help="fix misheard words with Claude Code")
        sp.add_argument("--threads", type=int, default=4)
        sp.add_argument("--min-silence", type=float, default=0.25, help="pause length that splits phrases")

    def cut_opts(sp):
        sp.add_argument("--pad", type=float, default=0.08, help="seconds kept before and after speech")
        sp.add_argument("--max-gap", type=float, default=0.35, help="pauses up to this long are kept")
        sp.add_argument("--keep-fillers", action="store_true", help="don't cut uh/um")
        sp.add_argument("--filler", action="append", help="extra filler word to cut (repeatable)")

    sp = sub.add_parser("transcribe"); transcribe_opts(sp); sp.set_defaults(fn=cmd_transcribe)
    sp = sub.add_parser("cut"); sp.add_argument("project"); cut_opts(sp); sp.set_defaults(fn=cmd_cut)
    sp = sub.add_parser("render"); sp.add_argument("project"); sp.add_argument("-o", "--output"); sp.set_defaults(fn=cmd_render)
    sp = sub.add_parser("srt"); sp.add_argument("project"); sp.add_argument("-o", "--output")
    sp.add_argument("--edited", action="store_true", help="use the cut timeline"); sp.add_argument("--max-words", type=int, default=4)
    sp.set_defaults(fn=cmd_srt)
    sp = sub.add_parser("autocut"); transcribe_opts(sp); cut_opts(sp); sp.add_argument("--max-words", type=int, default=4)
    sp.set_defaults(fn=cmd_autocut)

    sp = sub.add_parser("export", help="render project.json (captions, titles, cuts) to MP4")
    sp.add_argument("project"); sp.add_argument("-o", "--output")

    def run_export(a):
        from .render import render_project
        out = render_project(a.project, a.output, progress=lambda f: print(f"\r{f:5.0%}", end="", flush=True))
        print(f"\nSaved {out}")

    sp.set_defaults(fn=run_export)

    sp = sub.add_parser("autoedit", help="auto edit project.json (quick rules, or Claude with --claude)")
    sp.add_argument("project"); sp.add_argument("--claude", action="store_true")
    sp.add_argument("--instructions", default=""); sp.add_argument("--reference", help="reel whose style to copy")

    def run_autoedit(a):
        proj = Path(a.project).resolve()
        if a.reference:
            from .style import extract_style
            print(extract_style(a.reference, proj / "style"))
        if a.claude:
            from .agent import claude_auto_edit
            print(claude_auto_edit(proj, a.instructions, on_message=print))
        else:
            from .autoedit import quick_auto_edit
            data = _read(proj / "project.json")
            print(quick_auto_edit(data))
            _write(proj / "project.json", data)

    sp.set_defaults(fn=run_autoedit)

    sp = sub.add_parser("validate", help="check project.json")
    sp.add_argument("project")

    def run_validate(a):
        from .autoedit import validate
        errs = validate(_read(Path(a.project) / "project.json"))
        print("\n".join(errs) if errs else "project.json is valid")
        sys.exit(1 if errs else 0)

    sp.set_defaults(fn=run_validate)

    sp = sub.add_parser("style", help="extract a reference reel's pacing and frames")
    sp.add_argument("reference"); sp.add_argument("-o", "--output", required=True)
    sp.set_defaults(fn=lambda a: print(__import__("reelkit_engine.style", fromlist=["x"]).extract_style(a.reference, a.output)))

    sp = sub.add_parser("serve", help="start the editor in your browser")
    sp.add_argument("--port", type=int, default=4220)
    sp.add_argument("--projects", help="folder for projects (default: Videos/ReelKit)")
    sp.add_argument("--model", default="turbo")
    sp.add_argument("--language", default="taglish")
    sp.add_argument("--no-browser", action="store_true")

    def run_serve(a):
        from .server import serve
        serve(a.port, a.projects, a.model, a.language, not a.no_browser)

    sp.set_defaults(fn=run_serve)

    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
