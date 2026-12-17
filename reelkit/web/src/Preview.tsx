import { useEffect, useRef, useState, type CSSProperties, type RefObject } from 'react';
import { activeWordIndex, type CaptionClip, type Project, type TextClip } from './model';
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
          const px = ts.size * ch * scale;
          return (
            <div key={c.id} className="overlay-text" style={{ top: `${c.y * 100}%`, ...lookCss(ts, scale, px) }}>
              <span className="caption-line" style={ts.box ? boxCss(ts.box, px) : undefined}>{c.text}</span>
            </div>
          );
        })}
        {caption && (() => {
          const px = cs.size * ch * scale;
          const active = activeWordIndex(caption, time);
          return (
            <div className="overlay-text caption" style={{ top: `${cs.y * 100}%`, ...lookCss(cs, scale, px) }}>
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
        })()}
      </div>
    </div>
  );
}
