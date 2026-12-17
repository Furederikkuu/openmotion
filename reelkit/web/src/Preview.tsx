import { useEffect, useRef, useState, type CSSProperties, type RefObject } from 'react';
import { activeWordIndex, type CaptionClip, type Project, type TextClip } from './model';
import { captionStyle, titleStyle } from './styles';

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

export function Preview({ project, time, src, video }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const { width: cw, height: ch } = project.canvas;
  const size = useFit(box, cw, ch);
  const scale = size.width / cw;

  const visible = (k: 'captions' | 'text') =>
    project.tracks.filter((t) => t.kind === k && !t.hidden).flatMap((t) => t.clips as (CaptionClip | TextClip)[]);
  const titles = (visible('text') as TextClip[]).filter((c) => time >= c.start && time < c.end);
  const caption = (visible('captions') as CaptionClip[]).find((c) => time >= c.start && time < c.end);
  const cs = captionStyle(project.captionStyle);

  return (
    <div className="preview-box" ref={box}>
      <div className="canvas" style={{ width: size.width, height: size.height }}>
        <video
          ref={video}
          src={src}
          preload="auto"
          playsInline
          style={{ objectFit: project.canvas.fit === 'contain' ? 'contain' : 'cover' }}
        />
        {titles.map((c) => {
          const ts = titleStyle(c.style);
          return (
            <div
              key={c.id}
              className="overlay-text"
              style={{
                top: `${c.y * 100}%`,
                fontFamily: `'${ts.font}', sans-serif`,
                fontWeight: ts.weight,
                fontSize: ts.size * ch * scale,
                color: ts.color,
                textTransform: ts.uppercase ? 'uppercase' : 'none',
                ...stroke(ts.outline, ts.outlineWidth * scale),
              }}
            >
              {c.text}
            </div>
          );
        })}
        {caption && (
          <div
            className="overlay-text caption"
            style={{
              top: `${cs.y * 100}%`,
              fontFamily: `'${cs.font}', sans-serif`,
              fontWeight: cs.weight,
              fontSize: cs.size * ch * scale,
              color: cs.color,
              textTransform: cs.uppercase ? 'uppercase' : 'none',
              ...stroke(cs.outline, cs.outlineWidth * scale),
            }}
          >
            <span
              className="caption-line"
              style={cs.box ? { background: cs.box, padding: `${0.25 * cs.size * ch * scale}px ${0.5 * cs.size * ch * scale}px`, borderRadius: 0.2 * cs.size * ch * scale } : undefined}
            >
              {caption.words.map((w, i) => (
                <span key={i} style={i === activeWordIndex(caption, time) ? { color: cs.active } : undefined}>
                  {w.text}{' '}
                </span>
              ))}
            </span>
          </div>
        )}
      </div>
    </div>
  );
}
