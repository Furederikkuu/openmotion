import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api, type Job } from './api';
import {
  addCutoutTracks,
  duration,
  newId,
  removedRanges,
  rippleDelete,
  rippleOverlay,
  sortClips,
  spreadWords,
  splitClip,
  type AnyClip,
  type CaptionClip,
  type Project,
  type TextClip,
  type Track,
  type VideoClip,
} from './model';
import { AutoEdit } from './AutoEdit';
import { Preview } from './Preview';
import { CAPTION_STYLES, TITLE_STYLES } from './styles';
import { Timeline, type Selection } from './Timeline';
import { usePlayback } from './usePlayback';
import { useProject } from './useProject';

const fmt = (t: number) => `${Math.floor(t / 60)}:${(t % 60).toFixed(1).padStart(4, '0')}`;

function mapTrack(p: Project, trackId: string, fn: (t: Track) => Track): Project {
  return { ...p, tracks: p.tracks.map((t) => (t.id === trackId ? fn(t) : t)) };
}

export function Editor({ id, onExit }: { id: string; onExit: () => void }) {
  const { project, error, saveState, preview, commit, undo, redo, canUndo, canRedo } = useProject(id);
  const video = useRef<HTMLVideoElement>(null);
  const pb = usePlayback(project, video);
  const [sel, setSel] = useState<Selection>(null);
  const [zoom, setZoom] = useState(40);
  const [exporting, setExporting] = useState<Job | null>(null);
  const [autoOpen, setAutoOpen] = useState(false);
  const [cutoutJob, setCutoutJob] = useState<Job | null>(null);
  const [cutoutVersion, setCutoutVersion] = useState(0);
  const hasCutout = !!project?.tracks.some((t) => t.kind === 'cutout');

  const startCutout = async () => {
    try {
      const { job } = await api.cutoutStart(id);
      setCutoutJob({ id: job, state: 'running', progress: 0, message: 'Starting', error: null });
      const iv = setInterval(async () => {
        try {
          const j = await api.job(job);
          setCutoutJob(j);
          if (j.state === 'running') return;
          clearInterval(iv);
          if (j.state === 'done') {
            setCutoutVersion((v) => v + 1);
            commit((p) => addCutoutTracks(p));
          }
        } catch (e) {
          clearInterval(iv);
          setCutoutJob({ id: job, state: 'error', progress: 0, message: 'Failed', error: String((e as Error).message) });
        }
      }, 700);
    } catch (e) {
      setCutoutJob({ id: 'x', state: 'error', progress: 0, message: 'Failed', error: String((e as Error).message) });
    }
  };

  const addBehindText = () => {
    const t = pb.time;
    const clip: TextClip = { id: newId('t'), start: t, end: t + 3, text: 'dark', style: 'serif-big', y: 0.3 };
    commit((p) => ({ ...p, tracks: p.tracks.map((tr) => (tr.id === 'behind' && tr.kind === 'text' ? { ...tr, clips: sortClips([...tr.clips, clip]) } : tr)) }));
    setSel({ trackId: 'behind', clipId: clip.id });
  };

  const startExport = async () => {
    try {
      const { job } = await api.exportStart(id);
      setExporting({ id: job, state: 'running', progress: 0, message: 'Starting', error: null });
      const iv = setInterval(async () => {
        try {
          const j = await api.job(job);
          setExporting(j);
          if (j.state !== 'running') clearInterval(iv);
        } catch (e) {
          clearInterval(iv);
          setExporting({ id: job, state: 'error', progress: 0, message: 'Failed', error: String((e as Error).message) });
        }
      }, 700);
    } catch (e) {
      setExporting({ id: 'x', state: 'error', progress: 0, message: 'Failed', error: String((e as Error).message) });
    }
  };

  const selected = useMemo(() => {
    if (!project || !sel) return null;
    const track = project.tracks.find((t) => t.id === sel.trackId);
    const clip = (track?.clips as AnyClip[] | undefined)?.find((c) => c.id === sel.clipId);
    return track && clip ? { track, clip } : null;
  }, [project, sel]);

  const split = useCallback(() => {
    if (!project) return;
    const t = pb.time;
    commit((p) => ({
      ...p,
      tracks: p.tracks.map((tr) => {
        // Split the selected clip, or every clip under the playhead when nothing is selected.
        const clips: AnyClip[] = [];
        for (const c of tr.clips as AnyClip[]) {
          const target = sel ? sel.clipId === c.id : true;
          const parts = target ? splitClip(c, t) : null;
          clips.push(...(parts ?? [c]));
        }
        return { ...tr, clips } as Track;
      }),
    }));
  }, [project, pb.time, sel, commit]);

  const remove = useCallback(() => {
    if (!project || !selected) return;
    const { track, clip } = selected;
    commit((p) => {
      if (track.kind === 'video') {
        // Ripple: close the gap and pull captions and titles along with the video.
        const ids = new Set([clip.id]);
        const removed = removedRanges(track.clips, ids);
        return {
          ...p,
          tracks: p.tracks.map((tr) => {
            if (tr.id === track.id) return { ...tr, clips: rippleDelete(tr.clips as typeof track.clips, ids) } as Track;
            if (tr.kind === 'captions') return { ...tr, clips: rippleOverlay(tr.clips, removed) };
            if (tr.kind === 'text') return { ...tr, clips: rippleOverlay(tr.clips, removed) };
            return tr;
          }),
        };
      }
      return mapTrack(p, track.id, (tr) => ({ ...tr, clips: (tr.clips as AnyClip[]).filter((c) => c.id !== clip.id) }) as Track);
    });
    setSel(null);
  }, [project, selected, commit]);

  const addTitle = () => {
    const t = pb.time;
    const clip: TextClip = { id: newId('t'), start: t, end: t + 2.5, text: 'Your hook here', style: 'lg-highlight', y: 0.2 };
    commit((p) => {
      const has = p.tracks.some((tr) => tr.kind === 'text');
      const tracks = has ? p.tracks : [...p.tracks, { id: 'titles', kind: 'text', name: 'Titles', clips: [] } as Track];
      return { ...p, tracks: tracks.map((tr) => (tr.kind === 'text' && tr.id === (has ? tr.id : 'titles') ? { ...tr, clips: sortClips([...tr.clips, clip]) } : tr)) as Track[] };
    });
    const tr = project?.tracks.find((x) => x.kind === 'text');
    setSel({ trackId: tr?.id ?? 'titles', clipId: clip.id });
  };

  const updateClip = (patch: Partial<CaptionClip & TextClip>, undoStep = true) => {
    if (!selected) return;
    const fn = (p: Project) =>
      mapTrack(p, selected.track.id, (tr) => ({
        ...tr,
        clips: (tr.clips as AnyClip[]).map((c) => {
          if (c.id !== selected.clip.id) return c;
          const next = { ...c, ...patch } as AnyClip;
          if ('words' in next && patch.text !== undefined) (next as CaptionClip).words = spreadWords(patch.text, next.start, (next as CaptionClip).end);
          return next;
        }),
      }) as Track);
    if (undoStep) commit(fn);
    else preview(fn);
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement).tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      const mod = e.ctrlKey || e.metaKey;
      if (e.code === 'Space') {
        e.preventDefault();
        pb.toggle();
      } else if (mod && e.key.toLowerCase() === 'z') {
        e.preventDefault();
        if (e.shiftKey) redo();
        else undo();
      } else if (mod && e.key.toLowerCase() === 'y') {
        e.preventDefault();
        redo();
      } else if (e.key.toLowerCase() === 's' && !mod) split();
      else if (e.key === 'Delete' || e.key === 'Backspace') remove();
      else if (e.key === 'ArrowLeft') pb.seek(pb.time - (e.shiftKey ? 1 : 1 / 30));
      else if (e.key === 'ArrowRight') pb.seek(pb.time + (e.shiftKey ? 1 : 1 / 30));
      else if (e.key === 'Escape') setSel(null);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [pb, undo, redo, split, remove]);

  if (error) return <div className="center-msg">Couldn't open this project: {error} <button onClick={onExit}>Back</button></div>;
  if (!project) return <div className="center-msg">Loading…</div>;

  const captions = sortClips(project.tracks.filter((t) => t.kind === 'captions').flatMap((t) => t.clips as CaptionClip[]));
  const total = duration(project);

  return (
    <div className="editor">
      <header className="topbar">
        <button className="ghost" onClick={onExit}>← Projects</button>
        <strong className="title">{project.name}</strong>
        <span className={`save save-${saveState}`}>{{ saved: 'Saved', saving: 'Saving…', unsaved: 'Unsaved', error: 'Save failed' }[saveState]}</span>
        <div className="spacer" />
        <button onClick={() => setAutoOpen(true)} disabled={saveState !== 'saved'} title="Let ReelKit or Claude make a first edit">Auto edit</button>
        <button onClick={undo} disabled={!canUndo} title="Undo (Ctrl+Z)">Undo</button>
        <button onClick={redo} disabled={!canRedo} title="Redo (Ctrl+Shift+Z)">Redo</button>
        {exporting ? (
          <span className="export-status">
            {exporting.state === 'running' && `Exporting ${Math.round(exporting.progress * 100)}%`}
            {exporting.state === 'done' && <a href={`${api.mediaUrl(id, 'export.mp4')}?v=${exporting.id}`} download={`${project.name}.mp4`}>Download MP4</a>}
            {exporting.state === 'error' && <span className="error" title={exporting.error ?? ''}>Export failed</span>}
          </span>
        ) : null}
        <button className="primary" onClick={startExport} disabled={exporting?.state === 'running' || saveState !== 'saved'} title={saveState !== 'saved' ? 'Waiting for the project to save' : 'Render captions, titles and cuts to MP4'}>
          Export MP4
        </button>
      </header>

      <div className="workspace">
        <section className="stage">
          <Preview project={project} time={pb.time} src={api.mediaUrl(id, project.source.file)} video={video} cutoutSrc={hasCutout ? `${api.mediaUrl(id, 'person.webm')}?v=${cutoutVersion}` : null} />
          <div className="transport">
            <button className="play" onClick={pb.toggle}>{pb.playing ? 'Pause' : 'Play'}</button>
            <span className="tc">{fmt(pb.time)} / {fmt(total)}</span>
          </div>
        </section>

        <aside className="side">
          <div className="panel">
            <h3>Captions look</h3>
            <div className="chips">
              {CAPTION_STYLES.map((s) => (
                <button key={s.id} className={project.captionStyle === s.id ? 'chip on' : 'chip'} onClick={() => commit((p) => ({ ...p, captionStyle: s.id }))}>
                  {s.label}
                </button>
              ))}
            </div>
          </div>

          {selected && selected.track.kind === 'video' && (
            <div className="panel">
              <h3>Video clip</h3>
              <label>
                Punch in {Math.round(((selected.clip as VideoClip).zoom ?? 1) * 100)}%
                <input type="range" min={1} max={1.6} step={0.01} value={(selected.clip as VideoClip).zoom ?? 1}
                  onChange={(e) => updateClip({ zoom: Number(e.target.value) } as never, false)} onPointerUp={() => commit()} />
              </label>
              <label>
                Focus left to right
                <input type="range" min={0} max={1} step={0.01} value={(selected.clip as VideoClip).fx ?? 0.5}
                  onChange={(e) => updateClip({ fx: Number(e.target.value) } as never, false)} onPointerUp={() => commit()} />
              </label>
              <label>
                Focus top to bottom
                <input type="range" min={0} max={1} step={0.01} value={(selected.clip as VideoClip).fy ?? 0.35}
                  onChange={(e) => updateClip({ fy: Number(e.target.value) } as never, false)} onPointerUp={() => commit()} />
              </label>
              <button className="danger" onClick={remove}>Delete clip (closes the gap)</button>
            </div>
          )}

          {selected && selected.track.kind !== 'video' && selected.track.kind !== 'cutout' && (
            <div className="panel">
              <h3>{selected.track.kind === 'captions' ? 'Caption' : 'Title'}</h3>
              <textarea
                value={(selected.clip as CaptionClip).text}
                onChange={(e) => updateClip({ text: e.target.value }, false)}
                onBlur={() => commit()}
                rows={3}
              />
              {selected.track.kind === 'text' && (
                <>
                  <label>
                    Look
                    <select value={(selected.clip as TextClip).style} onChange={(e) => updateClip({ style: e.target.value })}>
                      {TITLE_STYLES.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
                    </select>
                  </label>
                  <label>
                    Height on screen
                    <input type="range" min={0.05} max={0.95} step={0.01} value={(selected.clip as TextClip).y}
                      onChange={(e) => updateClip({ y: Number(e.target.value) }, false)} onPointerUp={() => commit()} />
                  </label>
                </>
              )}
              <button className="danger" onClick={remove}>Delete</button>
            </div>
          )}

          <div className="panel grow">
            <h3>Transcript <small>click a line to jump there</small></h3>
            <ol className="transcript">
              {captions.map((c) => (
                <li
                  key={c.id}
                  className={pb.time >= c.start && pb.time < c.end ? 'now' : ''}
                  onClick={() => {
                    pb.seek(c.start);
                    const tr = project.tracks.find((t) => t.kind === 'captions' && (t.clips as CaptionClip[]).some((x) => x.id === c.id));
                    if (tr) setSel({ trackId: tr.id, clipId: c.id });
                  }}
                >
                  <span className="ts">{fmt(c.start)}</span> {c.text}
                </li>
              ))}
            </ol>
          </div>
        </aside>
      </div>

      <div className="tools">
        <button onClick={split} title="Split at playhead (S)">Split</button>
        <button onClick={remove} disabled={!selected} title="Delete (Del). Deleting video closes the gap.">Delete</button>
        <button onClick={addTitle}>Add title</button>
        {hasCutout ? (
          <button onClick={addBehindText} title="Big text that sits behind you">Add text behind you</button>
        ) : (
          <button onClick={startCutout} disabled={cutoutJob?.state === 'running'} title="Separate you from the background so text can go behind you">
            {cutoutJob?.state === 'running' ? `Cutting out ${Math.round(cutoutJob.progress * 100)}%` : 'Cut me out'}
          </button>
        )}
        {cutoutJob?.state === 'error' && <span className="error small" title={cutoutJob.error ?? ''}>Cut-out failed</span>}
        <div className="spacer" />
        <label className="zoom">
          Zoom
          <input type="range" min={8} max={200} value={zoom} onChange={(e) => setZoom(Number(e.target.value))} />
        </label>
      </div>
      {autoOpen && <AutoEdit id={id} onClose={() => setAutoOpen(false)} onApplied={(p) => commit(() => p)} />}
      <Timeline
        project={project}
        time={pb.time}
        pxPerSec={zoom}
        selection={sel}
        onSelect={setSel}
        onSeek={pb.seek}
        preview={preview}
        commit={commit}
        onToggleTrack={(tid) => commit((p) => mapTrack(p, tid, (t) => ({ ...t, hidden: !t.hidden }) as Track))}
      />
    </div>
  );
}
