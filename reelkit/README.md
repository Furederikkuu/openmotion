# ReelKit

ReelKit is a lean, local reel editor for talking-head videos. It runs on your own laptop: no Docker, database or paid cloud service. "ReelKit" is a working name.

This folder is independent of the OpenMotion app in the rest of this repository.

## Status

| Step | What | State |
|---|---|---|
| 2 | Local Taglish transcription and dead-air cutting (`engine/`) | Done |
| 3 | Editor app with layered timeline and preview | Next |
| 4 | Brand caption presets and MP4 export | Planned |
| 5 | Person cut-out with text behind the speaker | Planned |
| 6 | One-click auto edit with Claude and style copying | Planned |
| 7 | Windows start script and how-to | Planned |

## Engine: transcription and dead-air cutting

Needs Python 3.10+ and FFmpeg on PATH.

```sh
cd reelkit/engine
python -m venv .venv
.venv/Scripts/activate        # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
python -m reelkit_engine autocut "C:/Users/me/Videos/raw.mp4" -p projects/my-reel
```

The first run downloads the free speech models (about 1 GB for Whisper medium) from the sherpa-onnx GitHub releases into `~/.reelkit/models` (change with `REELKIT_MODELS`).

`autocut` writes into the project folder:

- `transcript.json`: what was said, with phrase and word timings on the original clip.
- `edit.json`: the pieces to keep after removing pauses and filler sounds, plus the transcript moved onto the cut timeline.
- `cut.mp4`: the clip with dead air removed.
- `captions-edited.srt`: short caption cards (4 words) timed to `cut.mp4`.

The steps can also run one at a time: `transcribe`, `cut`, `render`, `srt`. Run `python -m reelkit_engine <step> -h` for options. Useful ones:

- `--language tl` (default) handles Taglish; use `en` for English-only clips.
- `--model small` is about 3x faster than `medium`, a little less accurate.
- `--max-gap 0.35` keeps pauses up to this many seconds; lower it for a tighter, faster edit.
- `--filler ano --filler parang` also cuts those words when said on their own.

Word timings are estimated inside each short phrase (the Whisper export used has no word timestamps), which is close enough for reel captions.

Tests: `python -m unittest discover -s tests -t .`
