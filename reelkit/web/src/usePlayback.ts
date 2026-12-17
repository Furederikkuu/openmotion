import { useCallback, useEffect, useRef, useState, type RefObject } from 'react';
import { clipEnd, duration, videoAt, type Project } from './model';

/** Plays the edited timeline by steering one <video> of the source across clips. */
export function usePlayback(project: Project | null, video: RefObject<HTMLVideoElement | null>) {
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const t = useRef(0);
  const proj = useRef(project);
  proj.current = project;
  const clipId = useRef<string | null>(null);

  const syncVideo = useCallback(
    (at: number, force: boolean) => {
      const v = video.current;
      const p = proj.current;
      if (!v || !p) return null;
      const hit = videoAt(p, at);
      if (!hit) {
        clipId.current = null;
        v.style.visibility = 'hidden';
        return null;
      }
      v.style.visibility = 'visible';
      if (force || hit.clip.id !== clipId.current || Math.abs(v.currentTime - hit.sourceTime) > 0.3) {
        v.currentTime = hit.sourceTime;
      }
      clipId.current = hit.clip.id;
      return hit;
    },
    [video],
  );

  const seek = useCallback(
    (at: number) => {
      const p = proj.current;
      at = Math.max(0, Math.min(at, p ? duration(p) : 0));
      t.current = at;
      setTime(at);
      syncVideo(at, true);
    },
    [syncVideo],
  );

  const pause = useCallback(() => {
    setPlaying(false);
    video.current?.pause();
  }, [video]);

  const play = useCallback(() => {
    const p = proj.current;
    if (!p) return;
    if (t.current >= duration(p) - 0.05) seek(0);
    setPlaying(true);
  }, [seek]);

  useEffect(() => {
    if (!playing) return;
    let raf = 0;
    let last = performance.now();
    const loop = (now: number) => {
      const p = proj.current;
      const v = video.current;
      const dt = (now - last) / 1000;
      last = now;
      if (!p || !v) return;
      const total = duration(p);
      const hit = syncVideo(t.current, false);
      if (hit) {
        if (v.paused) v.play().catch(() => undefined);
        // While the video is moving, let it drive the clock so sound stays in sync.
        const fromVideo = hit.clip.start + (v.currentTime - hit.clip.in);
        t.current = v.seeking || Math.abs(fromVideo - t.current) > 0.3 ? t.current + dt : fromVideo;
        if (v.currentTime >= hit.clip.out - 0.02) t.current = clipEnd(hit.clip) + 0.0005;
      } else {
        if (!v.paused) v.pause();
        t.current += dt;
      }
      if (t.current >= total) {
        t.current = total;
        setTime(total);
        setPlaying(false);
        v.pause();
        return;
      }
      setTime(t.current);
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [playing, syncVideo, video]);

  // Keep the paused frame right after edits move clips under the playhead.
  useEffect(() => {
    if (!playing) syncVideo(t.current, false);
  }, [project, playing, syncVideo]);

  return { time, playing, play, pause, seek, toggle: () => (playing ? pause() : play()) };
}
