"""Local web server for the ReelKit editor.

  python -m reelkit_engine serve [--port 4220] [--projects DIR]

Serves the built editor (../web/dist) and a small JSON API. Everything stays on this
computer; the server listens on 127.0.0.1 only.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
import traceback
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import cuts
from .media import load_audio, probe
from .project import build_project

WEB_DIST = Path(__file__).resolve().parents[2] / "web" / "dist"
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm"}


def default_projects_dir() -> Path:
    env = os.environ.get("REELKIT_PROJECTS")
    if env:
        return Path(env)
    videos = Path.home() / "Videos"
    return (videos if videos.exists() else Path.home()) / "ReelKit"


def _slug(name: str) -> str:
    s = re.sub(r"[^\w\- ]", "", name).strip().replace(" ", "-")[:40] or "reel"
    return f"{s}-{time.strftime('%Y%m%d-%H%M%S')}"


def _write_json(path: Path, data: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


class Jobs:
    def __init__(self):
        self.lock = threading.Lock()
        self.items: dict[str, dict] = {}

    def create(self, kind: str, project: str) -> dict:
        job = {"id": uuid.uuid4().hex[:12], "kind": kind, "project": project, "state": "running",
               "progress": 0.0, "message": "Starting", "error": None}
        with self.lock:
            self.items[job["id"]] = job
        return job

    def update(self, job: dict, **kw) -> None:
        with self.lock:
            job.update(kw)

    def get(self, job_id: str) -> dict | None:
        with self.lock:
            j = self.items.get(job_id)
            return dict(j) if j else None


CORRECTIONS_HELP = """# ReelKit caption fixes. One per line: wrong word = right word
# Every new import applies these to its captions. Matching ignores upper/lower case.
# Example:
# Local Garage = Lokal Garage
"""


def create_app(projects_dir: Path, model: str = "turbo", language: str = "taglish") -> FastAPI:
    projects_dir.mkdir(parents=True, exist_ok=True)
    if not (projects_dir / "corrections.txt").exists():
        (projects_dir / "corrections.txt").write_text(CORRECTIONS_HELP, encoding="utf-8")
    if not (projects_dir / "vocabulary.txt").exists():
        from .proofread import VOCAB_HELP
        (projects_dir / "vocabulary.txt").write_text(VOCAB_HELP, encoding="utf-8")
    app = FastAPI(title="ReelKit")
    jobs = Jobs()
    transcribers: dict[tuple, object] = {}
    transcribe_lock = threading.Lock()

    def project_dir(pid: str) -> Path:
        if not re.fullmatch(r"[\w\-]+", pid):
            raise HTTPException(400, "Bad project id")
        d = projects_dir / pid
        if not (d / "project.json").exists() and not (d / "status.json").exists():
            raise HTTPException(404, "Project not found")
        return d

    def corrections_file() -> Path:
        f = projects_dir / "corrections.txt"
        if not f.exists():
            f.write_text(CORRECTIONS_HELP, encoding="utf-8")
        return f

    def vocabulary_file() -> Path:
        f = projects_dir / "vocabulary.txt"
        if not f.exists():
            from .proofread import VOCAB_HELP
            f.write_text(VOCAB_HELP, encoding="utf-8")
        return f

    def run_import(job: dict, folder: Path, name: str, lang: str, size: str, max_gap: float,
                   proofread: bool = False) -> None:
        try:
            from .speech import Transcriber, detect_speech, load_corrections, whisper_language

            src = folder / "source.mp4" if (folder / "source.mp4").exists() else next(folder.glob("source.*"))
            meta = probe(src)
            if not meta["hasAudio"]:
                raise RuntimeError("This video has no sound to transcribe.")
            jobs.update(job, message="Reading audio", progress=0.02)
            audio = load_audio(src)
            jobs.update(job, message="Finding speech", progress=0.05)
            phrases = detect_speech(audio)
            jobs.update(job, message=f"Loading Whisper {size} (first time downloads it)", progress=0.08)
            with transcribe_lock:
                key = (size, whisper_language(lang))
                if key not in transcribers:
                    transcribers[key] = Transcriber(size, whisper_language(lang))
                tr = transcribers[key]

                def progress(i, n, text):
                    jobs.update(job, message=f"Transcribing {i}/{n}", progress=0.1 + 0.85 * i / max(n, 1))

                segments = tr.transcribe(audio, phrases, progress, load_corrections(corrections_file()))
            proof_note = None
            if proofread and segments:
                from .proofread import load_vocabulary, proofread_segments
                from .speech import apply_corrections

                jobs.update(job, message="Claude is proofreading the captions", progress=0.96)
                try:
                    segments, changed = proofread_segments(segments, lang, load_vocabulary(vocabulary_file()))
                    fixes = load_corrections(corrections_file())
                    for s in segments:
                        s["text"] = apply_corrections(s["text"], fixes)
                    proof_note = f"Claude fixed {changed} caption line(s)"
                except Exception as exc:  # keep Whisper's captions if Claude isn't available
                    proof_note = f"Proofreading skipped: {exc}"
            transcript = {
                "schema": 1, "language": lang, "model": f"whisper-{size}",
                "phrases": [[round(p.start, 3), round(p.end, 3)] for p in phrases], "segments": segments,
                "proofread": proof_note,
            }
            _write_json(folder / "transcript.json", transcript)
            keep = cuts.keep_ranges([tuple(p) for p in transcript["phrases"]], meta["duration"], max_gap=max_gap)
            keep = cuts.subtract(keep, cuts.filler_cuts(segments))
            edit = {"keep": [list(k) for k in keep], "segments": cuts.remap_segments(segments, keep)}
            _write_json(folder / "edit.json", edit)
            source = {"file": src.name, **meta}
            _write_json(folder / "project.json", build_project(name, source, edit))
            (folder / "status.json").unlink(missing_ok=True)
            jobs.update(job, state="done", progress=1.0, message=proof_note or "Ready")
        except Exception as exc:  # report to the UI instead of dying silently
            traceback.print_exc()
            _write_json(folder / "status.json", {"state": "error", "error": str(exc)})
            jobs.update(job, state="error", error=str(exc), message="Failed")

    @app.get("/api/health")
    def health():
        return {"ok": True, "projectsDir": str(projects_dir), "model": model, "language": language,
                "claude": shutil.which("claude") is not None}

    @app.get("/api/projects")
    def list_projects():
        out = []
        for d in sorted(projects_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if not d.is_dir():
                continue
            pj, st = d / "project.json", d / "status.json"
            if pj.exists():
                data = json.loads(pj.read_text(encoding="utf-8"))
                out.append({"id": d.name, "name": data.get("name", d.name), "state": "ready",
                            "updated": pj.stat().st_mtime})
            elif st.exists():
                data = json.loads(st.read_text(encoding="utf-8"))
                out.append({"id": d.name, "name": data.get("name", d.name), "state": data.get("state"),
                            "error": data.get("error"), "job": data.get("job"), "updated": st.stat().st_mtime})
        return out

    @app.post("/api/projects")
    def create_project(
        file: UploadFile = File(...),
        name: str = Form(""),
        lang: str = Form(language),
        size: str = Form(model),
        max_gap: float = Form(0.35),
        proofread: bool = Form(False),
    ):
        ext = Path(file.filename or "").suffix.lower()
        if ext not in VIDEO_EXT:
            raise HTTPException(400, f"Unsupported file type {ext or '(none)'}; use MP4, MOV, MKV or WebM.")
        title = name.strip() or Path(file.filename).stem
        pid = _slug(title)
        folder = projects_dir / pid
        folder.mkdir(parents=True)
        with open(folder / f"source{ext}", "wb") as fh:
            shutil.copyfileobj(file.file, fh, 1 << 20)
        job = jobs.create("import", pid)
        _write_json(folder / "status.json", {"state": "processing", "name": title, "job": job["id"]})
        threading.Thread(target=run_import, args=(job, folder, title, lang, size, max_gap, proofread), daemon=True).start()
        return {"id": pid, "job": job["id"]}

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str):
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(404, "Job not found (the server may have restarted)")
        return job

    @app.get("/api/projects/{pid}")
    def get_project(pid: str):
        d = project_dir(pid)
        return JSONResponse(json.loads((d / "project.json").read_text(encoding="utf-8")))

    @app.put("/api/projects/{pid}")
    def save_project(pid: str, body: dict):
        d = project_dir(pid)
        if body.get("schema") != 1 or not isinstance(body.get("tracks"), list):
            raise HTTPException(400, "Not a ReelKit project")
        # Keep a rolling backup so a bad save can be undone by hand.
        shutil.copyfile(d / "project.json", d / "project.prev.json")
        _write_json(d / "project.json", body)
        return {"ok": True}

    export_lock = threading.Lock()

    def run_export(job: dict, folder: Path) -> None:
        from .render import render_project

        try:
            with export_lock:  # one export at a time keeps the laptop responsive
                jobs.update(job, message="Rendering")
                render_project(folder, folder / "export.mp4",
                               progress=lambda f: jobs.update(job, progress=round(f, 3), message="Rendering"))
            jobs.update(job, state="done", progress=1.0, message="Ready", file="export.mp4")
        except Exception as exc:
            traceback.print_exc()
            jobs.update(job, state="error", error=str(exc), message="Failed")

    @app.post("/api/projects/{pid}/export")
    def export(pid: str):
        d = project_dir(pid)
        job = jobs.create("export", pid)
        threading.Thread(target=run_export, args=(job, d), daemon=True).start()
        return {"job": job["id"]}

    def run_cutout(job: dict, folder: Path) -> None:
        from .cutout import make_cutout

        try:
            project = json.loads((folder / "project.json").read_text(encoding="utf-8"))
            with export_lock:
                jobs.update(job, message="Cutting you out of the background")
                make_cutout(folder / project["source"]["file"], folder,
                            progress=lambda f: jobs.update(job, progress=round(f, 3)))
            jobs.update(job, state="done", progress=1.0, message=proof_note or "Ready")
        except Exception as exc:
            traceback.print_exc()
            jobs.update(job, state="error", error=str(exc), message="Failed")

    @app.post("/api/projects/{pid}/cutout")
    def cutout(pid: str):
        d = project_dir(pid)
        job = jobs.create("cutout", pid)
        threading.Thread(target=run_cutout, args=(job, d), daemon=True).start()
        return {"job": job["id"]}

    def run_auto_edit(job: dict, folder: Path, mode: str, instructions: str, ref: Path | None) -> None:
        from .agent import claude_auto_edit
        from .autoedit import quick_auto_edit
        from .style import extract_style

        try:
            if ref is not None:
                jobs.update(job, message="Studying the reference video", progress=0.05)
                st = extract_style(ref, folder / "style")
                jobs.update(job, message=f"Reference: {st['shots']} shots, about {st['averageShot'] or 0:.1f}s each")
            if mode == "claude":
                summary = claude_auto_edit(folder, instructions, on_message=lambda m: jobs.update(job, message=m))
            else:
                project = json.loads((folder / "project.json").read_text(encoding="utf-8"))
                every = 4.0
                if ref is not None:
                    st = json.loads((folder / "style" / "stats.json").read_text(encoding="utf-8"))
                    every = max(1.5, min(8.0, st.get("averageShot") or 4.0))
                r = quick_auto_edit(project, every=every)
                _write_json(folder / "project.json", project)
                summary = (f"Split into {r['splits']} more clips, {r['punchIns']} punch-ins"
                           + (", added a hook title." if r["hookTitle"] else "."))
            jobs.update(job, state="done", progress=1.0, message=summary)
        except Exception as exc:
            traceback.print_exc()
            jobs.update(job, state="error", error=str(exc), message="Failed")

    @app.post("/api/projects/{pid}/auto-edit")
    def auto_edit(pid: str, mode: str = Form("quick"), instructions: str = Form(""),
                  reference: UploadFile | None = File(None)):
        d = project_dir(pid)
        if mode not in {"quick", "claude"}:
            raise HTTPException(400, "mode must be quick or claude")
        if mode == "claude":
            from .agent import find_claude
            try:
                find_claude()
            except RuntimeError as exc:
                raise HTTPException(400, str(exc))
        ref = None
        if reference is not None and reference.filename:
            ext = Path(reference.filename).suffix.lower()
            if ext not in VIDEO_EXT:
                raise HTTPException(400, "The reference must be a video file.")
            ref = d / f"reference{ext}"
            with open(ref, "wb") as fh:
                shutil.copyfileobj(reference.file, fh, 1 << 20)
        job = jobs.create("auto-edit", pid)
        threading.Thread(target=run_auto_edit, args=(job, d, mode, instructions, ref), daemon=True).start()
        return {"job": job["id"]}

    @app.get("/api/projects/{pid}/transcript")
    def get_transcript(pid: str):
        d = project_dir(pid)
        return JSONResponse(json.loads((d / "transcript.json").read_text(encoding="utf-8")))

    @app.get("/api/projects/{pid}/media/{name}")
    def media(pid: str, name: str):
        d = project_dir(pid)
        path = (d / name).resolve()
        if path.parent != d.resolve() or not path.is_file():
            raise HTTPException(404, "No such file")
        return FileResponse(path)

    if WEB_DIST.exists():
        app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")
    else:
        @app.get("/")
        def no_ui():
            return JSONResponse({"error": f"Editor not built: {WEB_DIST} is missing."}, status_code=500)

    return app


def serve(port: int = 4220, projects: str | None = None, model: str = "turbo", language: str = "taglish",
          open_browser: bool = True) -> None:
    import uvicorn
    import webbrowser

    pdir = Path(projects) if projects else default_projects_dir()
    url = f"http://127.0.0.1:{port}"
    print(f"ReelKit is running at {url}\nProjects folder: {pdir}\nPress Ctrl+C to stop.")
    if open_browser:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    uvicorn.run(create_app(pdir, model, language), host="127.0.0.1", port=port, log_level="warning")
