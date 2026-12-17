import { describe, expect, it } from 'vitest';
import { clipEnd, moveClip, removedRanges, rippleDelete, rippleOverlay, splitClip, trimClip, videoAt, type CaptionClip, type Project, type VideoClip } from './model';

const v = (id: string, start: number, i: number, o: number): VideoClip => ({ id, start, in: i, out: o });
const cap = (id: string, words: [string, number, number][]): CaptionClip => ({
  id, start: words[0][1], end: words[words.length - 1][2], text: words.map((w) => w[0]).join(' '),
  words: words.map(([text, start, end]) => ({ text, start, end })),
});
const project = (clips: VideoClip[]): Project => ({
  schema: 1, name: 't', canvas: { width: 1080, height: 1920, fps: 30, fit: 'cover' },
  source: { file: 's.mp4', duration: 60, width: 1080, height: 1920 }, captionStyle: 'clean',
  tracks: [{ id: 'main', kind: 'video', name: 'Main', clips }],
});

describe('timeline model', () => {
  it('maps timeline time to source time', () => {
    const p = project([v('a', 0, 2, 5), v('b', 3, 10, 12)]);
    expect(videoAt(p, 1)?.sourceTime).toBe(3);
    expect(videoAt(p, 4)?.clip.id).toBe('b');
    expect(videoAt(p, 4)?.sourceTime).toBe(11);
    expect(videoAt(p, 6)).toBeNull();
  });

  it('splits a video clip at the playhead', () => {
    const [l, r] = splitClip(v('a', 1, 10, 14), 2)!;
    expect([l.start, l.in, l.out]).toEqual([1, 10, 11]);
    expect([r.start, r.in, r.out]).toEqual([2, 11, 14]);
  });

  it('splits captions between words', () => {
    const [l, r] = splitClip(cap('c', [['a', 0, 0.5], ['b', 0.5, 1]]), 0.6)!;
    expect(l.text).toBe('a');
    expect(r.text).toBe('b');
  });

  it('trims video without going past the source', () => {
    expect(trimClip(v('a', 0, 1, 3), 'start', -5, 60).in).toBe(0);
    expect(trimClip(v('a', 0, 58, 59), 'end', 10, 60).out).toBe(60);
  });

  it('moves caption words with the clip', () => {
    const c = moveClip(cap('c', [['a', 1, 2]]), 3);
    expect(c.words[0]).toMatchObject({ start: 3, end: 4 });
  });

  it('ripple delete closes the gap and shifts captions', () => {
    const clips = [v('a', 0, 0, 2), v('b', 2, 5, 7), v('c', 4, 9, 10)];
    const ids = new Set(['b']);
    const out = rippleDelete(clips, ids);
    expect(out.map((c) => [c.id, c.start])).toEqual([['a', 0], ['c', 2]]);
    expect(clipEnd(out[1])).toBe(3);
    const caps = rippleOverlay([cap('x', [['gone', 2.5, 3], ['kept', 4.2, 4.6]])], removedRanges(clips, ids));
    expect(caps[0].text).toBe('kept');
    expect(caps[0].start).toBeCloseTo(2.2);
  });
});
