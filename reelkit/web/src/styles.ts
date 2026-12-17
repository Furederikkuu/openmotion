// Caption and title looks. The preview draws these with CSS; the exporter (step 4)
// reads the same values so the MP4 matches what you see.

export type CaptionStyle = {
  id: string;
  label: string;
  font: string;
  weight: number;
  size: number; // fraction of canvas height
  color: string;
  active: string; // colour of the word being spoken
  outline: string;
  outlineWidth: number; // px at 1080 wide
  box: string | null; // background pill colour, or none
  uppercase: boolean;
  y: number; // vertical centre, fraction of canvas height
};

export const CAPTION_STYLES: CaptionStyle[] = [
  { id: 'clean', label: 'Clean', font: 'Manrope', weight: 800, size: 0.034, color: '#FFFFFF', active: '#FFE14D', outline: '#000000', outlineWidth: 6, box: null, uppercase: false, y: 0.68 },
  { id: 'lokal', label: 'Lokal Garage', font: 'Manrope', weight: 800, size: 0.036, color: '#FFFFFF', active: '#F5B301', outline: '#0B0B0C', outlineWidth: 7, box: null, uppercase: false, y: 0.7 },
  { id: 'pill', label: 'Pill', font: 'Manrope', weight: 700, size: 0.03, color: '#FFFFFF', active: '#FFFFFF', outline: 'transparent', outlineWidth: 0, box: '#1E1B4B', uppercase: false, y: 0.7 },
  { id: 'bold', label: 'Bold caps', font: 'Archivo Black', weight: 400, size: 0.04, color: '#FFFFFF', active: '#22D3EE', outline: '#000000', outlineWidth: 8, box: null, uppercase: true, y: 0.66 },
];

export type TitleStyle = { id: string; label: string; font: string; weight: number; size: number; color: string; outline: string; outlineWidth: number; uppercase: boolean };

export const TITLE_STYLES: TitleStyle[] = [
  { id: 'hook', label: 'Hook', font: 'Archivo Black', weight: 400, size: 0.06, color: '#FFFFFF', outline: '#000000', outlineWidth: 10, uppercase: true },
  { id: 'hook-gold', label: 'Hook gold', font: 'Archivo Black', weight: 400, size: 0.06, color: '#F5B301', outline: '#0B0B0C', outlineWidth: 10, uppercase: true },
  { id: 'serif-big', label: 'Big serif', font: 'Georgia', weight: 700, size: 0.12, color: '#1E1B4B', outline: 'transparent', outlineWidth: 0, uppercase: false },
];

export const captionStyle = (id: string) => CAPTION_STYLES.find((s) => s.id === id) ?? CAPTION_STYLES[0];
export const titleStyle = (id: string) => TITLE_STYLES.find((s) => s.id === id) ?? TITLE_STYLES[0];
