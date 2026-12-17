import { useEffect, useRef, useState, type CSSProperties, type RefObject } from 'react';
import { activeWordIndex, videoAt, videoTransform, type Project } from './model';
import { captionStyle, titleStyle, type TextLook } from './styles';

type Props = { project: Project; time: number; src: string; video: RefObject<HTMLVideoElement | null> };

function useFit(box: RefObject<HTMLDivElement | null>, w: number, h: number) {
  const [size, setSize] = useState({ width: 0, height: 0 });
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(() => {
      const s = Math.min(el.clientWidth / w, el.clientHeight / h);
      setSize({ width: Math.floor(w * s), height: Math.floor(h * s) });
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [box, w, h]);
  return size;
}

const stroke = (color: string, px: number): CSSProperties =>
  px > 0 && color !== 'transparent' ? { WebkitTextStroke: `${px}px ${color}`, paintOrder: 'stroke fill' } : {};

function lookCss(l: TextLook, scale: number, px: number): CSSProperties {
  return {
    fontFamily: `'${l.font}', sans-serif`,
    fontWeight: l.weight,
    fontSize: px,
    color: l.color,
    letterSpacing: `${l.letterSpacing}em`,
    textTransform: l.uppercase ? 'uppercase' : 'none',
    ...stroke(l.outline, l.outlineWidth * scale),
  };
}

const boxCss = (color: string, px: number): CSSProperties => ({
  background: color,
  padding: `${0.16 * px}px`,
  borderRadius: 0.06 * px,
});

type Props2 = Props & { cutoutSrc: string | null };

/** Keeps the cut-out video on the same frame as the main video. */
function useFollow(main: RefObject<HTMLVideoElement | null>, follower: RefObject<HTMLVideoElement | null>, on: boolean) {
  useEffect(() => {
    const m = main.current;
    if (!m || !on) return;
    let raf = 0;
    const tick = () => {
      const f = follower.current;
      if (f && f.readyState > 0) {
        if (Math.abs(f.currentTime - m.currentTime) > (m.paused ? 0.02 : 0.12)) f.currentTime = m.currentTime;
        if (m.paused !== f.paused) (m.paused ? f.pause() : f.play().catch(() => undefined));
        f.style.visibility = m.style.visibility;
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [main, follower, on]);
}

export function Preview({ project, time, src, video, cutoutSrc }: Props2) {
  const box = useRef<HTMLDivElement>(null);
  const person = useRef<HTMLVideoElement>(null);
  const { width: cw, height: ch } = project.canvas;
  const size = useFit(box, cw, ch);
  const scale = size.width / cw;
  const cs = captionStyle(project.captionStyle);
  const transform = videoTransform(videoAt(project, time)?.clip);
  const fit = { objectFit: project.canvas.fit === 'contain' ? 'contain' : 'cover', transform } as const;
  const showCutout = !!cutoutSrc && project.tracks.some((t) => t.kind === 'cutout' && !t.hidden);
  useFollow(video, person, showCutout);

  const layers = project.tracks.map((track) => {
    if (track.hidden) return null;
    if (track.kind === 'cutout') {
      return showCutout ? <video key={track.id} ref={person} src={cutoutSrc!} muted preload="auto" playsInline style={fit} /> : null;
    }
    if (track.kind === 'text') {
      return track.clips
        .filter((c) => time >= c.start && time < c.end)
        .map((c) => {
          const ts = titleStyle(c.style);
          const px = ts.size * ch * scale;
          return (
            <div key={c.id} className="overlay-text" style={{ top: `${c.y * 100}%`, ...lookCss(ts, scale, px) }}>
              <span className="caption-line" style={ts.box ? boxCss(ts.box, px) : undefined}>{c.text}</span>
            </div>
          );
        });
    }
    if (track.kind === 'captions') {
      const caption = track.clips.find((c) => time >= c.start && time < c.end);
      if (!caption) return null;
      const px = cs.size * ch * scale;
      const active = activeWordIndex(caption, time);
      return (
        <div key={caption.id} className="overlay-text caption" style={{ top: `${cs.y * 100}%`, ...lookCss(cs, scale, px) }}>
          <span className="caption-line" style={cs.box ? boxCss(cs.box, px) : undefined}>
            {caption.words.map((w, i) => (
              <span key={i}>
                <span
                  style={
                    i === active
                      ? { color: cs.active, fontWeight: cs.activeWeight, ...(cs.activeBox ? { ...boxCss(cs.activeBox, px), padding: `${0.16 * px}px ${0.4 * px}px`, margin: `0 ${-0.16 * px}px` } : {}) }
                      : undefined
                  }
                >
                  {w.text}
                </span>{' '}
              </span>
            ))}
          </span>
        </div>
      );
    }
    return null;
  });

  return (
    <div className="preview-box" ref={box}>
      <div className="canvas" style={{ width: size.width, height: size.height }}>
        <video ref={video} src={src} preload="auto" playsInline style={fit} />
        {layers}
      </div>
    </div>
  );
}
