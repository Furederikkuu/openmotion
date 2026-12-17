# ReelKit: how to use it

## One-time setup (Windows)

1. **Python 3.11 or newer**: install from https://www.python.org/downloads/ and tick **Add python.exe to PATH**.
2. **FFmpeg**: open PowerShell and run `winget install Gyan.FFmpeg`.
3. **ReelKit**: download https://github.com/furederikkuu/openmotion/archive/refs/heads/claude/project-thread-7zswki.zip, unzip it, and open the `reelkit` folder inside.
4. Optional, for **Auto edit with Claude**: install Claude Code from https://claude.com/claude-code, open a terminal, run `claude` once and sign in with your Claude account.

## Every day

1. Double-click **Start ReelKit.bat**. The first start installs ReelKit's parts (a few minutes). The editor opens in your browser at http://127.0.0.1:4220. Keep the black window open while you work; close it to stop ReelKit.
2. Drop a raw clip on the page. Pick **Taglish / Filipino** or **English**. The first import downloads the speech model (about 1 GB, once).
3. ReelKit transcribes the clip, cuts the pauses and "uh/um", adds captions, and opens the timeline.
4. Make it yours:
   - **Captions look**: pick **Lokal Garage** for the black-and-white brand look.
   - **Auto edit**: **Quick** adds punch-ins and a hook title instantly. **With Claude** follows your instructions, for example "keep it under 45 seconds and hook on the price". Attach a reference reel to copy its pacing.
   - **Cut me out**, then **Add text behind you** for big words behind the speaker.
   - Click a transcript line to jump there. Select a caption or title to change its text. Drag clips to move them, drag their edges to trim. `S` splits, `Delete` removes, `Space` plays, `Ctrl+Z` undoes.
5. **Export MP4**, then **Download MP4**. The file is 1080x1920 with sound levelled for Reels and TikTok.

Projects are saved automatically in `Videos\ReelKit`.

## Fixing words the captions keep getting wrong

Pick the language before you drop the clip: **Taglish**, **Tagalog only** or **English**. If Claude Code is installed and signed in, leave **Proofread with Claude** ticked: it fixes misheard words using the list in `vocabulary.txt` (Videos\ReelKit). Add your clients' brand names, products and places there, one per line.


Open `corrections.txt` in your ReelKit projects folder (Videos\ReelKit) and add one line per fix, like `Local Garage = Lokal Garage`. New imports use it. For a clip you already imported, click the caption on the timeline and edit the text.

## If something goes wrong

- "FFmpeg was not found": run `winget install Gyan.FFmpeg`, then close and reopen the black window.
- A broken first setup: delete the `engine\.venv` folder and start again.
- "Claude Code isn't installed": Quick auto edit still works. For Claude, follow step 4 of the setup.
