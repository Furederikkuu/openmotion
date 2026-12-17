// Caption and title looks, shared with the exporter (engine/reelkit_engine/render.py
// reads styles.json) so the MP4 matches the preview. Sizes are fractions of canvas
// height, outline widths are pixels on a 1080-wide canvas, letterSpacing is in em.
import data from './styles.json';

export type TextLook = {
  id: string;
  label: string;
  font: string;
  weight: number;
  size: number;
  color: string;
  outline: string;
  outlineWidth: number;
  box: string | null;
  uppercase: boolean;
  letterSpacing: number;
};
export type CaptionStyle = TextLook & { active: string; activeBox: string | null; activeWeight: number; y: number };
export type TitleStyle = TextLook;

export const CAPTION_STYLES = data.captions as CaptionStyle[];
export const TITLE_STYLES = data.titles as TitleStyle[];

export const captionStyle = (id: string) => CAPTION_STYLES.find((s) => s.id === id) ?? CAPTION_STYLES[0];
export const titleStyle = (id: string) => TITLE_STYLES.find((s) => s.id === id) ?? TITLE_STYLES[0];
