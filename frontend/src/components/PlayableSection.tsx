/* What a DAP plays, and how far (DESIGN.md §15): formats down, sampling rates across.
   The filled length of a row is its limit, so there is no "none" to choose: full means unlimited. */
import { Fragment } from 'react';
import { Icon } from '../icons';
import { fmtLabel, mhz, vars } from '../lib/format';
import type { DeviceConfig, FormatInfo, Formats, Limit, Playable } from '../lib/types';
import { useS } from '../store';
import { Gh } from './ui';

const AXIS = [44100, 48000, 88200, 96000, 176400, 192000, 384000];
const DEPTH = [16, 24, 32];
const khz = (r: number) => String(+(r / 1000).toFixed(1));
const FULL: Limit = { rate: 0, bits: 0 };

/** What a file becomes when the DAP cannot play it (the same rule as `_fallback` in app/transcode.py). */
function fallback(cat: Formats, can: Playable, def: string, lossless: boolean): string | null {
  const [f] = def.split(':');
  if (can[f] && cat[f] && (lossless || !cat[f].lossless)) return def;
  const less = ['flac', 'alac', 'wav', 'aiff'], lossy = ['mp3', 'aac', 'vorbis', 'opus'];
  const to = (lossless ? [...less, ...lossy] : [...lossy, ...less]).find((x) => can[x]);
  return to ? (cat[to].default ? `${to}:${cat[to].default}` : to) : null;
}

export function PlayableSection({ d, set }: { d: DeviceConfig; set: (patch: Partial<DeviceConfig>) => void }) {
  const cat = useS((s) => s.formats);
  if (!cat) return null;
  const can = d.playable;
  const put = (f: string, lim: Limit | null) => {
    const next = { ...can };
    if (lim) next[f] = lim; else delete next[f];
    // A default the DAP no longer plays would be a setting that never happens.
    const gone = !lim && d.default_format.split(':')[0] === f;
    set({ playable: next, ...(gone ? { default_format: 'keep' } : {}) });
  };
  const missing = [true, false].filter((l) => Object.entries(cat).some(([f, i]) => i.lossless === l && !can[f]));
  return (
    <div className="grp"><Gh>再生できる形式</Gh>
      <div className="plays">
        <span />
        {AXIS.map((r) => <span key={r} className="ax num">{r === 176400 ? 176 : khz(r)}</span>)}
        <span className="ax unit head">kHz</span>
        {DEPTH.map((b) => <span key={b} className="ax num">{b}</span>)}
        <span className="ax unit head">bit</span>
        {Object.entries(cat).map(([f, info]) => <Row key={f} f={f} info={info} lim={can[f]} put={(l) => put(f, l)} />)}
      </div>
      {missing.length ? (
        <div className="plays-else">{missing.map((l) => {
          const to = fallback(cat, can, d.default_format, l);
          return <Fragment key={String(l)}><span>ほかの{l ? '可逆' : '非可逆'}形式</span><span className="sep">→</span><b>{to ? fmtLabel(to) : 'そのまま'}</b></Fragment>;
        })}</div>
      ) : null}
    </div>
  );
}

function Row({ f, info, lim, put }: { f: string; info: FormatInfo; lim?: Limit; put: (l: Limit | null) => void }) {
  const on = !!lim;
  const dsd = f === 'dsd';
  const top = (steps: number[]) => steps[steps.length - 1];
  // The last step is "no limit": there is nothing beyond it to hold back.
  const cell = (k: 'rate' | 'bits', steps: number[], v: number, unit: string, text: string, style = {}) => (
    <button key={`${k}${v}`} style={style} title={`${info.label} ${text} ${unit}`} aria-label={`${info.label} は ${text} ${unit} まで`}
      className={`cell${on && (!lim[k] || v <= lim[k]) ? ' in' : ''}${v === steps[0] ? ' first' : ''}${v === top(steps) ? ' last' : ''}`}
      aria-pressed={on && (lim[k] || top(steps)) === v}
      onClick={() => put({ ...(lim || FULL), [k]: v === top(steps) ? 0 : v })}>{dsd ? text : null}</button>
  );
  const from = (i: number, span = 1) => vars({ gridColumn: `${i} / span ${span}` });
  return <>
    <button className="fm" role="checkbox" aria-checked={on} onClick={() => put(on ? null : FULL)}>
      <span className="box">{on ? <Icon name="check" /> : null}</span>{info.label}
    </button>
    {dsd
      ? <>{info.rates.map((r, i) => cell('rate', info.rates, r, 'MHz', mhz(r), from([2, 4, 6][i], i === 2 ? 3 : 2)))}
        <span className="ax unit" style={from(9)}>MHz</span></>
      : info.rates.map((r) => cell('rate', info.rates, r, 'kHz', khz(r), from(AXIS.indexOf(r) + 2)))}
    {info.bits.map((b) => cell('bits', info.bits, b, 'bit', String(b), from(DEPTH.indexOf(b) + 10)))}
    <span className="eol" />
  </>;
}
