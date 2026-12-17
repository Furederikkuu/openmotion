// ReelKit project model. Mirrors engine/reelkit_engine/project.py.

export type Word = { text: string; start: number; end: number };
/** zoom > 1 punches in on the point (fx, fy), both 0..1 of the frame (default centre, upper third). */
export type VideoClip = { id: string; start: number; in: number; out: number; zoom?: number; fx?: number; fy?: number };
export type CaptionClip = { id: string; start: number; end: number; text: string; words: Word[] };
export type TextClip = { id: string; start: number; end: number; text: string; style: string; y: number };
export type AnyClip = VideoClip | CaptionClip | TextClip;

export type Track =
  | { id: string; kind: 'video'; name: string; clips: VideoClip[]; hidden?: boolean }
  | { id: string; kind: 'captions'; name: string; clips: CaptionClip[]; hidden?: boolean }
  | { id: string; kind: 'text'; name: string; clips: TextClip[]; hidden?: boolean }
  // The person cut out of the background; it follows the video track, so it has no clips.
  | { id: string; kind: 'cutout'; name: string; clips: never[]; hidden?: boolean };

export type Project = {
  schema: 1;
  name: string;
  canvas: { width: number; height: number; fps: number; fit: 'cover' | 'contain' };
  source: { file: string; duration: number; width: number; height: number };
  captionStyle: string;
  tracks: Track[];
};

export const MIN_CLIP = 0.1;

/** Add the cut-out layer with a "behind" text track under it, right above the video. */
export function addCutoutTracks(p: Project): Project {
  if (p.tracks.some((t) => t.kind === 'cutout')) return p;
  const vi = p.tracks.findIndex((t) => t.kind === 'video');
  const tracks = [...p.tracks];
  tracks.splice(vi + 1, 0,
    { id: 'behind', kind: 'text', name: 'Behind you', clips: [] },
    { id: 'cutout', kind: 'cutout', name: 'You', clips: [] },
  );
  return { ...p, tracks };
}

export const newId = (p: string) => p + Math.random().toString(36).slice(2, 10);

export const clipStart = (c: AnyClip) => c.start;
export const clipEnd = (c: AnyClip) => ('in' in c ? c.start + (c.out - c.in) : c.end);

export function duration(p: Project): number {
  let end = 0;
  for (const t of p.tracks) for (const c of t.clips as AnyClip[]) end = Math.max(end, clipEnd(c));
  return end;
}

export function videoAt(p: Project, t: number): { clip: VideoClip; sourceTime: number } | null {
  for (const track of p.tracks) {
    if (track.kind !== 'video' || track.hidden) continue;
    for (const c of track.clips) {
      if (t >= c.start && t < clipEnd(c)) return { clip: c, sourceTime: c.in + (t - c.start) };
    }
  }
  return null;
}

export function nextVideoStart(p: Project, t: number): number | null {
  let best: number | null = null;
  for (const track of p.tracks) {
    if (track.kind !== 'video') continue;
    for (const c of track.clips) if (c.start > t && (best === null || c.start < best)) best = c.start;
  }
  return best;
}

export const sortClips = <T extends AnyClip>(clips: T[]) => [...clips].sort((a, b) => a.start - b.start);

/** Re-time words evenly inside a caption after its text or length changed. */
export function spreadWords(text: string, start: number, end: number): Word[] {
  const words = text.split(/\s+/).filter(Boolean);
  const weights = words.map((w) => Math.max(w.replace(/[.,!?;:"']/g, '').length, 1) + 1);
  const total = weights.reduce((a, b) => a + b, 0) || 1;
  let t = start;
  return words.map((w, i) => {
    const d = ((end - start) * weights[i]) / total;
    const word = { text: w, start: round(t), end: round(t + d) };
    t += d;
    return word;
  });
}

export const round = (n: number) => Math.round(n * 1000) / 1000;

/** Move a clip; words inside captions move with it. */
export function moveClip<T extends AnyClip>(c: T, start: number): T {
  start = Math.max(0, round(start));
  const dt = start - c.start;
  if ('words' in c) {
    return { ...c, start, end: round(c.end + dt), words: c.words.map((w) => ({ ...w, start: round(w.start + dt), end: round(w.end + dt) })) };
  }
  if ('in' in c) return { ...c, start };
  return { ...c, start, end: round((c as TextClip).end + dt) };
}

/** Trim a clip edge to timeline time `t`. Video clips can't extend past their source. */
export function trimClip<T extends AnyClip>(c: T, edge: 'start' | 'end', t: number, sourceDuration: number): T {
  t = round(t);
  if ('in' in c) {
    const v = c as VideoClip;
    if (edge === 'start') {
      const newIn = Math.min(Math.max(0, v.in + (t - v.start)), v.out - MIN_CLIP);
      return { ...v, in: round(newIn), start: round(Math.max(0, v.start + (newIn - v.in))) } as T;
    }
    const newOut = Math.max(Math.min(sourceDuration, v.in + (t - v.start)), v.in + MIN_CLIP);
    return { ...v, out: round(newOut) } as T;
  }
  const x = c as CaptionClip | TextClip;
  const start = edge === 'start' ? Math.min(Math.max(0, t), x.end - MIN_CLIP) : x.start;
  const end = edge === 'end' ? Math.max(t, x.start + MIN_CLIP) : x.end;
  const out = { ...x, start, end };
  if ('words' in out) (out as CaptionClip).words = spreadWords(out.text, start, end);
  return out as T;
}

/** Split a clip at timeline time `t`; returns null when `t` isn't inside it. */
export function splitClip<T extends AnyClip>(c: T, t: number): [T, T] | null {
  t = round(t);
  if (t <= c.start + MIN_CLIP / 2 || t >= clipEnd(c) - MIN_CLIP / 2) return null;
  if ('in' in c) {
    const v = c as VideoClip;
    const cut = round(v.in + (t - v.start));
    return [{ ...v, out: cut } as T, { ...v, id: newId('v'), start: t, in: cut } as T];
  }
  if ('words' in c) {
    const x = c as CaptionClip;
    const left = x.words.filter((w) => (w.start + w.end) / 2 < t);
    const right = x.words.filter((w) => (w.start + w.end) / 2 >= t);
    if (!left.length || !right.length) return null;
    return [
      { ...x, end: t, text: left.map((w) => w.text).join(' '), words: left } as T,
      { ...x, id: newId('c'), start: t, text: right.map((w) => w.text).join(' '), words: right } as T,
    ];
  }
  const x = c as TextClip;
  return [{ ...x, end: t } as T, { ...x, id: newId('t'), start: t } as T];
}

/** Delete video clips and close the gap they leave on the same track (ripple). */
export function rippleDelete(clips: VideoClip[], ids: Set<string>): VideoClip[] {
  const sorted = sortClips(clips);
  const out: VideoClip[] = [];
  let shift = 0;
  for (const c of sorted) {
    if (ids.has(c.id)) {
      shift += c.out - c.in;
      continue;
    }
    out.push(shift ? { ...c, start: round(c.start - shift) } : c);
  }
  return out;
}

/** Timeline ranges removed by a ripple delete, used to shift captions with the video. */
export function removedRanges(clips: VideoClip[], ids: Set<string>): [number, number][] {
  return sortClips(clips)
    .filter((c) => ids.has(c.id))
    .map((c) => [c.start, clipEnd(c)] as [number, number]);
}

/** Apply ripple-removed ranges to caption/text clips: drop what was inside, shift what was after. */
export function rippleOverlay<T extends CaptionClip | TextClip>(clips: T[], removed: [number, number][]): T[] {
  const shiftAt = (t: number) => removed.reduce((s, [a, b]) => (t >= b ? s + (b - a) : s), 0);
  const inside = (t: number) => removed.some(([a, b]) => t >= a && t < b);
  const out: T[] = [];
  for (const c of clips) {
    if ('words' in c) {
      const words = (c as CaptionClip).words
        .filter((w) => !inside((w.start + w.end) / 2))
        .map((w) => ({ ...w, start: round(w.start - shiftAt(w.start)), end: round(w.end - shiftAt(w.start)) }));
      if (!words.length) continue;
      out.push({ ...c, start: words[0].start, end: words[words.length - 1].end, words, text: words.map((w) => w.text).join(' ') });
    } else {
      const mid = (c.start + c.end) / 2;
      if (inside(mid)) continue;
      const s = shiftAt(c.start);
      out.push({ ...c, start: round(c.start - s), end: round(c.end - s) });
    }
  }
  return out;
}

export function videoTransform(c: VideoClip | undefined): string {
  const z = c?.zoom ?? 1;
  if (z === 1) return 'none';
  const fx = c?.fx ?? 0.5;
  const fy = c?.fy ?? 0.35;
  // Scale around the focus point; matches the exporter's crop.
  return `translate(${(0.5 - fx) * (z - 1) * 100}%, ${(0.5 - fy) * (z - 1) * 100}%) scale(${z})`;
}

export function activeWordIndex(c: CaptionClip, t: number): number {
  return c.words.findIndex((w) => t >= w.start && t < w.end);
}
