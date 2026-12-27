import type { CSSProperties } from 'react';
import type { Device, Track } from './types';

export const mmss = (sec: number) => {
  const s = Math.round(sec || 0);
  const hh = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, x = s % 60;
  return (hh ? `${hh}:${String(m).padStart(2, '0')}` : `${m}`) + `:${String(x).padStart(2, '0')}`;
};
const gbn = (b: number) => (b >= 1e12 ? (b / 1e12).toFixed(2) : b >= 1e11 ? (b / 1e9).toFixed(0)
  : b >= 1e9 ? (b / 1e9).toFixed(b < 1e10 ? 2 : 1) : (b / 1e6).toFixed(0));
export const gb = (b: number) => (b >= 1e12 ? `${gbn(b)} TB` : b >= 1e9 ? `${gbn(b)} GB`
  : b >= 1e6 ? `${gbn(b)} MB` : `${Math.max(0, Math.ceil(b / 1e3))} KB`);
export const ago = (t: number | null | undefined) => {
  if (!t) return '';
  const d = Date.now() / 1000 - t;
  if (d < 90) return 'たった今';
  if (d < 3600) return `${Math.round(d / 60)}分前`;
  if (d < 86400) return `${Math.round(d / 3600)}時間前`;
  return `${Math.round(d / 86400)}日前`;
};
export const when = (t: number) => {
  const d = new Date(t * 1000);
  const p = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}/${p(d.getMonth() + 1)}/${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
};
/** Which part of a DAP a volume is; empty when the DAP is a single one. */
export const slotName = (d: Pick<Device, 'lun' | 'slots'>) => (d.slots < 2 ? '' : d.lun === 0 ? '本体' : d.slots === 2 ? 'SD' : `SD ${d.lun}`);
export const decibel = (g: number) => `${g < 0 ? '−' : '+'}${Math.abs(g).toFixed(1)} dB`;
export const devColor = (d: Pick<Device, 'color'> | null | undefined) => (d ? `var(--d${(d.color ?? 0) % 8})` : 'var(--fg-faint)');
export const fold = (s: string | null | undefined) => (s || '').normalize('NFKC').toLowerCase();
export const artSrc = (key: string | null | undefined, kind: 'thumb' | 'cover' = 'thumb') => (key ? `/api/art/${key}/${kind}` : undefined);
export const fmtTag = (t: Pick<Track, 'codec' | 'bits' | 'sample_rate'>) =>
  [t.codec, t.bits === 1 ? `${mhz(t.sample_rate)}MHz` : t.bits && t.sample_rate ? `${t.bits}/${+(t.sample_rate / 1000).toFixed(1)}` : ''].filter(Boolean).join(' ');
/** DSD rates by their usual names: 2.8, 5.6, 11.2 (cut off, not rounded). */
export const mhz = (r: number) => (Math.floor(r / 1e5) / 10).toFixed(1);
export const num = (n: number | null | undefined) => Number(n || 0).toLocaleString('ja-JP');

/* Audio format specs (see app/transcode.py) */
const FMT_LABEL: Record<string, string> = { flac: 'FLAC', alac: 'ALAC', wav: 'WAV', aiff: 'AIFF', dsd: 'DSD', mp3: 'MP3', aac: 'AAC', vorbis: 'Vorbis', opus: 'Opus' };
export function fmtLabel(spec: string | null | undefined) {
  if (!spec || spec === 'keep') return 'そのまま';
  if (spec === 'auto') return '既定';
  const [f, q] = spec.split(':');
  if (!q) return FMT_LABEL[f] || f;
  if (f === 'flac') return `FLAC ${q}`;
  if (f === 'vorbis') return `Vorbis ${q}`;
  if (q === 'v0') return `${FMT_LABEL[f]} V0`;
  return `${FMT_LABEL[f]} ${q}k`;
}

/** CSS custom properties as a style object. */
export const vars = (o: Record<string, string>) => o as CSSProperties;
