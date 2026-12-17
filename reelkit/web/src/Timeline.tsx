import { useRef, type PointerEvent as RPointerEvent } from 'react';
import { clipEnd, duration, moveClip, trimClip, type AnyClip, type Project, type Track } from './model';

export type Selection = { trackId: string; clipId: string } | null;

type Props = {
  project: Project;
  time: number;
  pxPerSec: number;
  selection: Selection;
  onSelect: (s: Selection) => void;
  onSeek: (t: number) => void;
  preview: (fn: (p: Project) => Project) => void;
  commit: (fn?: (p: Project) => Project) => void;
  onToggleTrack: (trackId: string) => void;
};

const SNAP_PX = 6;
const HEAD = 96; // track label column width

function label(track: Track, c: AnyClip): string {
  if (track.kind === 'video') return 'Clip';
  return (c as { text: string }).text;
}

export function Timeline({ project, time, pxPerSec, selection, onSelect, onSeek, preview, commit, onToggleTrack }: Props) {
  const scroller = useRef<HTMLDivElement>(null);
  const total = Math.max(duration(project), 1) + 5;
  const width = total * pxPerSec;

  const toTime = (clientX: number) => {
    const el = scroller.current!;
    const x = clientX - el.getBoundingClientRect().left + el.scrollLeft - HEAD;
    return Math.max(0, x / pxPerSec);
  };

  const snapPoints = (skipId: string) => {
    const pts = [0, time];
    for (const t of project.tracks)
      for (const c of t.clips as AnyClip[]) if (c.id !== skipId) pts.push(c.start, clipEnd(c));
    return pts;
  };
  const snap = (t: number, pts: number[]) => {
    for (const p of pts) if (Math.abs(p - t) * pxPerSec < SNAP_PX) return p;
    return t;
  };

  const startDrag = (e: RPointerEvent, track: Track, clip: AnyClip, mode: 'move' | 'start' | 'end') => {
    e.stopPropagation();
    e.preventDefault();
    onSelect({ trackId: track.id, clipId: clip.id });
    const x0 = e.clientX;
    const pts = snapPoints(clip.id);
    const len = clipEnd(clip) - clip.start;
    let moved = false;
    const update = (ev: PointerEvent) => {
      const dt = (ev.clientX - x0) / pxPerSec;
      if (!moved && Math.abs(ev.clientX - x0) < 3) return;
      moved = true;
      preview((p) => ({
        ...p,
        tracks: p.tracks.map((tr) => {
          if (tr.id !== track.id) return tr;
          const clips = (tr.clips as AnyClip[]).map((c) => {
            if (c.id !== clip.id) return c;
            if (mode === 'move') {
              let s = clip.start + dt;
              const sEnd = snap(s + len, pts);
              const sStart = snap(s, pts);
              s = sStart !== s ? sStart : sEnd !== s + len ? sEnd - len : s;
              return moveClip(clip, s);
            }
            const edgeT = snap((mode === 'start' ? clip.start : clipEnd(clip)) + dt, pts);
            return trimClip(clip, mode, edgeT, p.source.duration);
          });
          return { ...tr, clips } as Track;
        }),
      }));
    };
    const done = () => {
      window.removeEventListener('pointermove', update);
      window.removeEventListener('pointerup', done);
      if (moved) commit();
    };
    window.addEventListener('pointermove', update);
    window.addEventListener('pointerup', done);
  };

  const scrub = (e: RPointerEvent) => {
    onSelect(null);
    onSeek(toTime(e.clientX));
    const move = (ev: PointerEvent) => onSeek(toTime(ev.clientX));
    const up = () => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
  };

  const step = pxPerSec >= 80 ? 1 : pxPerSec >= 30 ? 2 : pxPerSec >= 12 ? 5 : 10;
  const ticks = [];
  for (let s = 0; s <= total; s += step) ticks.push(s);
  const rows = [...project.tracks].reverse(); // top track shown first

  return (
    <div className="timeline" ref={scroller}>
      <div className="tl-inner" style={{ width: width + HEAD }}>
        <div className="tl-ruler" onPointerDown={scrub}>
          <div className="tl-head" />
          {ticks.map((s) => (
            <span key={s} className="tick" style={{ left: HEAD + s * pxPerSec }}>
              {Math.floor(s / 60)}:{String(s % 60).padStart(2, '0')}
            </span>
          ))}
        </div>
        {rows.map((track) => (
          <div key={track.id} className={`tl-track kind-${track.kind}${track.hidden ? ' is-hidden' : ''}`}>
            <div className="tl-head">
              <span>{track.name}</span>
              <button className="icon-btn" title={track.hidden ? 'Show track' : 'Hide track'} onClick={() => onToggleTrack(track.id)}>
                {track.hidden ? '◌' : '●'}
              </button>
            </div>
            <div className="tl-lane" onPointerDown={scrub}>
              {(track.clips as AnyClip[]).map((c) => {
                const sel = selection?.clipId === c.id;
                return (
                  <div
                    key={c.id}
                    className={`clip${sel ? ' selected' : ''}`}
                    style={{ left: c.start * pxPerSec, width: Math.max(4, (clipEnd(c) - c.start) * pxPerSec) }}
                    onPointerDown={(e) => startDrag(e, track, c, 'move')}
                    title={label(track, c)}
                  >
                    <div className="edge left" onPointerDown={(e) => startDrag(e, track, c, 'start')} />
                    <span className="clip-label">{label(track, c)}</span>
                    <div className="edge right" onPointerDown={(e) => startDrag(e, track, c, 'end')} />
                  </div>
                );
              })}
            </div>
          </div>
        ))}
        <div className="playhead" style={{ left: HEAD + time * pxPerSec }} />
      </div>
    </div>
  );
}
