"""Proofread a transcript with Claude Code on this computer (the user's own Claude login).

Whisper hears Taglish well but often writes near-miss words ("dandil" for "released",
"Piatas" for "Payatas") and invents lines over music. Claude reads all the lines at
once, with the language choice and the user's vocabulary list, and returns the same
number of lines with the misheard words fixed. Timing is untouched: each line keeps
its start and end, and words are spread again across it.

Claude gets no tools and runs in an empty folder; only the transcript text is sent.
"""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path

from .agent import find_claude

LANGUAGE_RULES = {
    "tl": "The speaker talks in Tagalog/Filipino. Write standard Filipino spelling (e.g. \"ngayon\", \"nandito\", \"po\"). Keep English loan words only where the speaker clearly used them.",
    "taglish": "The speaker mixes Tagalog and English (Taglish). Keep every word in the language it was spoken: English words stay English, Tagalog words stay Tagalog. Never translate. Use the usual Taglish spelling (\"nyo\", \"yung\", \"na-release\").",
    "en": "The speaker talks in English, possibly with a Filipino accent and a few Filipino words such as \"po\", \"boss\" or \"bossing\". Keep those as spoken.",
}

VOCAB_HELP = """# Words and names ReelKit should spell right when proofreading captions.
# One per line. Brand names, places, products, slang. Lines starting with # are notes.
Lokal Garage
released / ma-release / na-release
walk-in buyer
bossing
unit
downpayment
cash
financing
assurance, peace of mind
San Jose del Monte (SJDM), Bulacan
Payatas
"""


NOT_SIGNED_IN = ("Claude Code isn't signed in on this computer. Open PowerShell, run `claude`, "
                 "type /login and sign in, then import again")


def load_vocabulary(path: Path) -> list[str]:
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    return [ln.strip() for ln in lines if ln.strip() and not ln.strip().startswith("#")]


def build_prompt(lines: list[str], language: str, vocabulary: list[str]) -> str:
    rules = LANGUAGE_RULES.get(language, LANGUAGE_RULES["taglish"])
    vocab = "\n".join(f"- {v}" for v in vocabulary) or "- (none)"
    numbered = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(lines))
    return f"""You are proofreading automatic captions for a short social media video (a Filipino car and motorcycle dealer's reel, or a similar talking-head clip). The speech recogniser often writes near-miss words that sound like what was said.

Language: {rules}

Words and names that appear in these videos (use these spellings):
{vocab}

Rules:
- Fix only words that were clearly misheard: non-words, wrong spellings of the names above, words that make no sense in context. Pick the word that sounds closest and fits.
- Don't rephrase, shorten, translate or improve correct speech. Keep fillers like "po", "boss", "guys".
- If a line is gibberish that is clearly not speech (song lyrics in another language, made-up lines like "Thank you for watching" over music), return an empty string for it.
- Keep exactly {len(lines)} lines, in the same order. Line N of your answer replaces line N.

Answer with only JSON, no other text: {{"lines": ["...", "..."]}}

Lines:
{numbered}
"""


def _parse_lines(text: str, n: int) -> list[str] | None:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    lines = data.get("lines") if isinstance(data, dict) else None
    if not isinstance(lines, list) or len(lines) != n or not all(isinstance(x, str) for x in lines):
        return None
    return [re.sub(r"\s+", " ", x).strip() for x in lines]


def ask_claude(prompt: str, model: str | None = None, timeout: int = 300) -> str:
    exe = find_claude()
    cmd = [exe, "-p", "Proofread the caption lines in the input as it describes.",
           "--output-format", "json",
           "--disallowedTools", "Bash,Edit,Write,Read,Glob,Grep,WebFetch,WebSearch,NotebookEdit,Task"]
    if model:
        cmd += ["--model", model]
    # Windows can keep the folder busy for a moment after Claude exits; don't let the
    # cleanup hide Claude's answer.
    with tempfile.TemporaryDirectory(prefix="reelkit-proof-", ignore_cleanup_errors=True) as empty:
        proc = subprocess.run(cmd, input=prompt, cwd=empty, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
    out = proc.stdout.strip()
    if "not logged in" in (out + (proc.stderr or "")).lower() or "/login" in out:
        raise RuntimeError(NOT_SIGNED_IN)
    try:
        result = json.loads(out)
    except json.JSONDecodeError:
        raise RuntimeError(f"Claude Code stopped (exit {proc.returncode}): {(proc.stderr or out).strip()[:300]}")
    if result.get("is_error"):
        raise RuntimeError(f"Claude Code reported an error: {str(result.get('result', ''))[:300]}")
    return str(result.get("result", ""))


def proofread_segments(segments: list[dict], language: str, vocabulary: list[str],
                       ask=ask_claude) -> tuple[list[dict], int]:
    """Return (new segments, number of lines changed). Raises if Claude can't be used;
    returns the input unchanged if Claude's answer doesn't line up."""
    from .speech import _spread_words

    if not segments:
        return segments, 0
    lines = [s["text"] for s in segments]
    fixed = None
    prompt = build_prompt(lines, language, vocabulary)
    for _ in range(2):  # one retry if the answer can't be read
        fixed = _parse_lines(ask(prompt), len(lines))
        if fixed is not None:
            break
    if fixed is None:
        raise RuntimeError("Claude's proofreading answer didn't match the captions, so they were kept as they were.")
    out, changed = [], 0
    for seg, text in zip(segments, fixed):
        if text != seg["text"]:
            changed += 1
        if not text:
            continue
        new = dict(seg, id=len(out), text=text)
        if text != seg["text"]:
            new["words"] = _spread_words(text, seg["start"], seg["end"])
        out.append(new)
    return out, changed
