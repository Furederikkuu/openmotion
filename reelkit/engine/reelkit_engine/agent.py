"""Claude auto edit: runs Claude Code on this computer, with the user's own Claude
login, to edit project.json.

Claude only gets file tools (Read, Edit, Write) inside the project folder. After it
finishes, ReelKit validates the project; if something is wrong Claude gets one more
turn with the list of problems, and if it is still wrong the previous project is put
back. Nothing is sent anywhere except through Claude Code itself.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from .autoedit import validate
from .render import load_styles

TOOLS = "Read,Edit,Write,Glob,Grep"


def find_claude() -> str:
    exe = shutil.which("claude")
    if not exe:
        raise RuntimeError(
            "Claude Code isn't installed on this computer. Install it from https://claude.com/claude-code, "
            "run `claude` once to sign in with your Claude account, then try again. "
            "Quick auto edit works without it."
        )
    return exe


def brief(project_dir: Path, instructions: str, has_style: bool) -> str:
    styles = load_styles()
    caption_looks = "\n".join(f"- `{s['id']}`: {s['label']}" for s in styles["captions"].values())
    title_looks = "\n".join(f"- `{s['id']}`: {s['label']}" for s in styles["titles"].values())
    project = json.loads((project_dir / "project.json").read_text(encoding="utf-8"))
    has_cutout = any(t["kind"] == "cutout" for t in project["tracks"])
    style_part = """
## Copy the reference style

The folder `style/` describes a reference reel the user wants to imitate:
`style/contact.jpg` (12 frames across the whole reel), `style/frames/shot_XX.jpg` (one
frame per shot) and `style/stats.json` (cut times, average shot length). Look at the images.
Match what this project can express: the pacing (split video clips so shots are about as
long as the reference's average, alternate punch-ins), whether and where titles appear,
which caption look is closest, title wording style (caps, length), and text behind the
speaker if the reference does that and a cut-out track exists. Don't copy the reference's
words, logos or brand.
""" if has_style else ""
    return f"""# ReelKit auto edit

You are editing a short vertical talking-head reel. Edit **only** `project.json` in this
folder. The user will review the result on a timeline, so make clean, deliberate edits.

## The user's instructions

{instructions.strip() or "Make this a punchy, engaging reel: keep every important sentence, tighten slow parts, add a hook title, and use punch-ins for rhythm."}

## project.json

Times are seconds on the edited timeline unless named in/out. Tracks draw bottom to top
(first track is the bottom layer).

- `tracks[kind=video].clips`: `{{id, start, in, out, zoom?, fx?, fy?}}` play source seconds
  `in`..`out` starting at timeline `start`. `zoom` 1 to 1.6 punches in on focus point
  `fx`, `fy` (0..1; 0.5, 0.35 frames a face). To remove a part, shorten or split clips and
  move later clips (and their captions and titles) earlier so there is no gap.
- `tracks[kind=captions].clips`: `{{id, start, end, text, words:[{{text,start,end}}]}}`. Each
  word's times must sit inside its caption. Keep captions in sync with the video when you
  move video; fix obvious transcription mistakes in `text` and the matching words.
- `tracks[kind=text].clips`: titles `{{id, start, end, text, style, y}}`; `y` is the vertical
  centre, 0 top to 1 bottom. The track with id `behind` (if present) draws behind the
  person because it sits under the cut-out track.{" A cut-out track exists." if has_cutout else " There is no cut-out track; don't add one."}
- `captionStyle`: one of
{caption_looks}
- Title `style`: one of
{title_looks}
- New ids: any unique short string.

Keep titles short (2 to 6 words). Keep text away from the bottom 15% (app buttons).
Lokal Garage work is black and white only: never use yellow or gold.
{style_part}
When you're done, reply with two or three sentences on what you changed.
"""


def _summarise(event: dict) -> str | None:
    if event.get("type") == "assistant":
        for part in event.get("message", {}).get("content", []):
            if part.get("type") == "tool_use":
                inp = part.get("input", {})
                target = Path(inp.get("file_path", "") or inp.get("pattern", "")).name
                return f"Claude: {part['name']} {target}".strip()
            if part.get("type") == "text" and part.get("text", "").strip():
                return "Claude: " + part["text"].strip().splitlines()[0][:140]
    return None


def _run(cmd: list[str], cwd: Path, on_message) -> dict:
    proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace")
    result: dict = {}
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "result":
            result = event
        msg = _summarise(event)
        if msg and on_message:
            on_message(msg)
    err = proc.stderr.read() if proc.stderr else ""
    code = proc.wait()
    if code != 0 and not result:
        raise RuntimeError(f"Claude Code stopped (exit {code}): {err.strip()[:400]}")
    if result.get("is_error"):
        raise RuntimeError(f"Claude Code reported an error: {str(result.get('result', ''))[:400]}")
    return result


def claude_auto_edit(project_dir: str | Path, instructions: str = "", on_message=None, model: str | None = None) -> str:
    pdir = Path(project_dir).resolve()
    exe = find_claude()
    has_style = (pdir / "style" / "stats.json").exists()
    (pdir / "BRIEF.md").write_text(brief(pdir, instructions, has_style), encoding="utf-8")
    backup = pdir / "project.before-auto-edit.json"
    shutil.copyfile(pdir / "project.json", backup)

    # The prompt goes right after -p: the tool-list flags take several values and
    # would swallow a prompt placed after them.
    flags = ["--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits",
            "--allowedTools", TOOLS, "--disallowedTools", "Bash,WebFetch,WebSearch"]
    if model:
        flags += ["--model", model]
    first = _run([exe, "-p", "Read BRIEF.md and follow it.", *flags], pdir, on_message)

    def problems() -> list[str]:
        try:
            return validate(json.loads((pdir / "project.json").read_text(encoding="utf-8")))
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            return [f"project.json can't be read: {exc}"]

    errs = problems()
    summary = str(first.get("result", "")).strip()
    if errs and first.get("session_id"):
        if on_message:
            on_message(f"Fixing {len(errs)} problem(s) in the edit")
        fix = "ReelKit found problems in project.json. Fix them, keeping your edit:\n- " + "\n- ".join(errs[:30])
        second = _run([exe, "-p", fix, "--resume", first["session_id"], *flags], pdir, on_message)
        summary = str(second.get("result", summary)).strip()
        errs = problems()
    if errs:
        shutil.copyfile(backup, pdir / "project.json")
        raise RuntimeError("Claude's edit had problems, so the previous version was kept: " + "; ".join(errs[:5]))
    return summary or "Done."
