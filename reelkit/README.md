# ReelKit

ReelKit is a lean, local reel editor for talking-head videos. It runs on your own laptop: no Docker, database or paid cloud service. "ReelKit" is a working name.

This folder is independent of the OpenMotion app in the rest of this repository.

## Status

| Step | What | State |
|---|---|---|
| 2 | Local Taglish transcription and dead-air cutting (`engine/`) | Done |
| 3 | Editor app with layered timeline and preview (`web/`) | Done |
| 4 | Brand caption presets and MP4 export | Done |
| 5 | Person cut-out with text behind the speaker | Done |
| 6 | One-click auto edit with Claude and style copying | Done |
| 7 | Windows start script and how-to | Done |

## Start

Windows: double-click `Start ReelKit.bat` (see [HOW-TO.md](HOW-TO.md) for the one-time setup). macOS/Linux: `./start.sh`. The first start creates `engine/.venv` and installs `engine/requirements.txt`.

## Editor

```sh
cd reelkit/engine
python -m reelkit_engine serve
```

This opens ReelKit at http://127.0.0.1:4220. Drop a raw clip in; it is transcribed, the dead air is cut and captions are added, then it opens on the timeline. Projects are saved in `Videos/ReelKit` (change with `--projects` or `REELKIT_PROJECTS`).

On the timeline: drag clips to move them, drag their edges to trim, `S` splits at the playhead (the selected clip, or everything under the playhead), `Delete` removes the selected clip (deleting video closes the gap and pulls the captions along), `Space` plays, arrow keys step a frame (`Shift` for a second), `Ctrl+Z` / `Ctrl+Shift+Z` undo and redo. Click a transcript line to jump to it; select a caption or title to edit its text. Every change saves automatically.

The editor is a React app in `web/`. The built copy in `web/dist` is committed so the laptop needs no Node.js; after changing it, run `npm install && npm run build` in `web/`. Fonts are Manrope and Archivo Black (SIL Open Font License, see `web/public/fonts`).

## Looks and export

Caption and title looks live in `web/src/styles.json`, shared by the preview and the exporter. The Lokal Garage looks are monochrome, with no yellow: white caps on black bars, the spoken word flipped to a white bar with bold black text, a white highlight bar, a black bar and a wide-spaced label for titles.

**Export MP4** renders the Main track cuts (gaps become black), scales to the 1080x1920 canvas, draws captions and titles with libass using the bundled fonts, and normalises sound to -14 LUFS. From the command line: `python -m reelkit_engine export PROJECT_DIR`.

## Text behind you

**Cut me out** separates the speaker from the background with MediaPipe's selfie segmenter (a 250 KB model downloaded once from Google's model storage; it runs on the laptop, about 1.5x real time on 4 CPU cores). It saves `mask.mp4` for the export and `person.webm` (with transparency) for the preview, then adds two tracks above the video: **Text behind you** and **You (cut out)**. Text on the first one appears behind the person; captions and titles on tracks above stay in front. The **Big serif** looks (DM Serif Display) suit this effect.

On Linux, MediaPipe needs the system EGL library (`apt install libegl1`); Windows and macOS need nothing extra.

## Auto edit

**Auto edit** in the editor has two modes. Either way the result lands on the timeline as one step you can undo.

- **Quick** (no AI): splits long clips at sentence ends (or every 4 seconds), alternates normal and punched-in framing, and adds a hook title from the first sentence.
- **With Claude**: runs Claude Code on this computer (`claude -p`), signed in with your own Claude subscription, so there is no API key and no extra cost per edit. Claude gets only file tools inside the project folder and edits `project.json` following `BRIEF.md`, which ReelKit writes with your instructions, the format and the allowed looks. ReelKit then validates the project; Claude gets one turn to fix any problems, otherwise the previous version is restored. Install Claude Code and run `claude` once to sign in first.

**Copy a reference reel**: attach a reference video in the Auto edit window. ReelKit measures its cuts and saves a contact sheet and one frame per shot into `style/`. Quick mode matches the average shot length; Claude also looks at the frames and copies the pacing, titles and closest caption look (never the reference's words or branding).

Every video clip can also be punched in by hand: select it and use **Punch in** and the focus sliders.

Command line: `python -m reelkit_engine autoedit PROJECT_DIR [--claude --instructions "..."] [--reference REF.mp4]` and `python -m reelkit_engine validate PROJECT_DIR`.

## Engine: transcription and dead-air cutting

Needs Python 3.10+ and FFmpeg on PATH.

```sh
cd reelkit/engine
python -m venv .venv
.venv/Scripts/activate        # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
python -m reelkit_engine autocut "C:/Users/me/Videos/raw.mp4" -p projects/my-reel
```

The first run downloads the free speech models (about 560 MB for Whisper turbo, the default) from the sherpa-onnx GitHub releases into `~/.reelkit/models` (change with `REELKIT_MODELS`).

`autocut` writes into the project folder:

- `transcript.json`: what was said, with phrase and word timings on the original clip.
- `edit.json`: the pieces to keep after removing pauses and filler sounds, plus the transcript moved onto the cut timeline.
- `cut.mp4`: the clip with dead air removed.
- `captions-edited.srt`: short caption cards (4 words) timed to `cut.mp4`.

The steps can also run one at a time: `transcribe`, `cut`, `render`, `srt`. Run `python -m reelkit_engine <step> -h` for options. Useful ones:

- `--language tl` (default) handles Taglish; use `en` for English-only clips.
- Language: `taglish` (default), `tl` (Tagalog only) or `en`. Taglish and Tagalog both use Whisper's Tagalog mode; the choice tells the proofreader how to spell.
- `turbo` is the default model: good for Taglish and about 3x faster than `medium`. `--model large-v3` (CLI only, 1 GB) was about 7x slower than turbo on a laptop and not clearly better on Taglish.
- **Proofread with Claude** (on by default when Claude Code is installed): after Whisper, Claude Code reads all caption lines with your `vocabulary.txt` (in the projects folder) and fixes misheard words, keeping timing. It uses your own Claude login, gets no tools, and only sees the caption text. CLI: `--proofread`.
- Captions get a few automatic fixes: lines Whisper invents over music ("Thank you very much.") are dropped, and known Taglish misses such as "dandil" become "released". Add your own in `corrections.txt` in the projects folder, one `wrong = right` per line; they apply to new imports. The brand name "Lokal Garage" is fixed automatically.
- `--max-gap 0.35` keeps pauses up to this many seconds; lower it for a tighter, faster edit.
- `--filler ano --filler parang` also cuts those words when said on their own.

Word timings are estimated inside each short phrase (the Whisper export used has no word timestamps), which is close enough for reel captions.

Tests: `python -m unittest discover -s tests -t .`
