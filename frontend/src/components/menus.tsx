/* Popovers (DESIGN.md §10): one at a time, anchored to the control that opened it. */
import { Fragment, useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import { Icon } from '../icons';
import { fmtLabel, gb, vars } from '../lib/format';
import type { Device, Playable } from '../lib/types';
import { api, clearSel, closePop, connected, cur, popover, S, set, setView, syncState, toast, useS } from '../store';
import { Dot } from './ui';

export function PopoverHost() {
  const pop = useS((s) => s.pop);
  const ref = useRef<HTMLDivElement>(null);
  const [style, setStyle] = useState<CSSProperties>({ visibility: 'hidden' });
  useLayoutEffect(() => {
    if (!pop) return;
    const r = pop.anchor.getBoundingClientRect();
    const w = pop.width || Math.max(240, r.width);
    const up = pop.up || r.bottom > innerHeight - 300;   // near the bottom edge: open upwards
    setStyle({ position: 'fixed', width: w, left: Math.max(8, Math.min(r.left, innerWidth - w - 8)),
      ...(up ? { bottom: innerHeight - r.top + 8 } : { top: r.bottom + 6 }) });
  }, [pop]);
  useEffect(() => {
    if (!pop) return;
    ref.current?.querySelector('input')?.focus();
    const down = (e: MouseEvent) => {
      const t = e.target as Element;
      if (ref.current && !ref.current.contains(t) && !t.closest('[aria-expanded="true"]')) closePop();
    };
    document.addEventListener('mousedown', down);
    return () => document.removeEventListener('mousedown', down);
  }, [pop]);
  if (!pop) return null;
  const { Body } = pop;
  return <div className="pop" role="menu" ref={ref} style={style}><Body /></div>;
}

export function PopRow({ lead, label, aux, onClick, className = 'row', disabled }:
  { lead?: ReactNode; label: ReactNode; aux?: ReactNode; onClick: () => void; className?: string; disabled?: boolean }) {
  return (
    <button className={className} role="menuitem" disabled={disabled} onClick={() => { closePop(); onClick(); }}>
      {lead || <span />}<span>{label}</span>{aux}
    </button>
  );
}

export const PopNote = ({ children }: { children: ReactNode }) => (
  <div className="row" style={{ color: 'var(--fg-faint)' }}><span />{children}</div>
);

/* Format picker: formats as rows; the chosen row opens its quality steps (DESIGN.md §15). */
export function formatMenu(anchor: HTMLElement, current: string, onPick: (v: string) => void,
  { auto = null, keep = true, can }: { auto?: string | null; keep?: boolean; can?: Playable } = {}) {
  popover(anchor, () => <FormatMenu current={current} onPick={onPick} auto={auto} keep={keep} can={can} />, { width: 260 });
}

function FormatMenu({ current, onPick, auto, keep, can }:
  { current: string; onPick: (v: string) => void; auto: string | null; keep: boolean; can?: Playable }) {
  const cat = useS((s) => s.formats) || {};
  const [cf, cq] = (current || 'keep').split(':');
  const [open, setOpen] = useState<string | null>(cf in cat ? cf : null);
  const pick = (v: string) => { closePop(); onPick(v); };
  return (
    <>
      {auto ? <PopRow lead={current === 'auto' ? <Icon name="check" /> : null} label="既定" aux={<span className="note">{auto}</span>} onClick={() => onPick('auto')} /> : null}
      {keep ? <PopRow lead={current === 'keep' ? <Icon name="check" /> : null} label="そのまま" onClick={() => onPick('keep')} /> : null}
      {auto || keep ? <div className="sep" /> : null}
      {/* What the DAP cannot play stays in its place, but cannot be chosen. */}
      {Object.entries(cat).filter(([, i]) => i.encode).map(([f, info]) => (
        <Fragment key={f}>
          <button className="row" role="menuitem" disabled={can && !can[f]} onClick={() => (info.q.length ? setOpen(f) : pick(f))}>
            {cf === f ? <Icon name="check" /> : <span />}<span>{info.label}</span><span className="note">{info.lossless ? '可逆' : ''}</span>
          </button>
          {open === f && info.q.length ? (
            <div className="qs">{info.q.map((q) => (
              <button key={q} aria-pressed={cf === f && cq === q} onClick={() => pick(`${f}:${q}`)}>
                {f === 'flac' ? `圧縮 ${q}` : f === 'vorbis' ? q : q === 'v0' ? 'V0' : `${q}k`}
              </button>
            ))}</div>
          ) : null}
        </Fragment>
      ))}
    </>
  );
}

export type What = { albums?: string[]; tracks?: string[]; playlists?: string[] };

/* Where can this go? The other connected DAPs; only mounted ones accept (DESIGN.md §12). */
export function transferMenu(anchor: HTMLElement, what: What) {
  popover(anchor, () => {
    const devices = useS((s) => s.devices);
    const dev = useS((s) => s.dev);
    const others = connected({ devices, dev, jobs: [] }).filter((d) => d.id !== dev);
    if (!others.length) return <PopNote>ほかの DAP が接続されていません</PopNote>;
    return <>{others.map((d) => (
      <PopRow key={d.id} lead={<Dot d={d} />} label={d.nickname} disabled={!d.mounted}
        aux={<span className="aux num">{d.mounted && d.usage ? gb(d.usage.free) : '未マウント'}</span>}
        onClick={() => transferDialog(d, what)} />
    ))}</>;
  }, { up: anchor.closest('.actionbar') != null, width: 260 });
}

interface Preview { tracks: number; converted: number; formats: string[] }
const previewOf = (d: Device, what: What) => api<Preview>('POST', '/transfer/preview', { to: d.id, ...what });
const converted = (p: Preview | null) => (p?.converted ? `再生できない ${p.converted} 曲は ${p.formats.map(fmtLabel).join('、')} に` : '');

async function doTransfer(d: Device, what: What, convert: boolean, p: Preview | null = null) {
  await api('POST', '/transfer', { from: S().dev, to: d.id, ...what, convert });
  toast(`→ ${d.nickname}${!convert && converted(p) ? ` · ${converted(p)}` : ''}`); clearSel(); syncState();
}

/* Two answers, two big buttons (DESIGN.md §12). When the target keeps files as they are,
   both answers are the same, so there is nothing to ask. */
async function transferDialog(d: Device, what: What) {
  if (!d.default_format || d.default_format === 'keep') { doTransfer(d, what, false, await previewOf(d, what)); return; }
  set({ dialog: () => <TransferDialog d={d} what={what} /> });
}

function TransferDialog({ d, what }: { d: Device; what: What }) {
  const src = cur();
  const first = useRef<HTMLButtonElement>(null);
  const [pre, setPre] = useState<Preview | null>(null);
  useEffect(() => { previewOf(d, what).then(setPre).catch(() => {}); }, [d, what]);
  const n = (what.albums || what.tracks || what.playlists || []).length;
  const unit = what.albums ? 'アルバム' : what.tracks ? '曲' : 'プレイリスト';
  const close = () => set({ dialog: null });
  const pick = (convert: boolean) => { close(); doTransfer(d, what, convert, pre); };
  useEffect(() => {
    first.current?.focus();
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.stopPropagation(); close(); } };
    document.addEventListener('keydown', onKey, true);
    return () => document.removeEventListener('keydown', onKey, true);
  }, []);
  // Each answer in the colour of the side it keeps faith with: converting follows the target, as-is the source.
  return (
    <div className="dialog-wrap" onClick={(e) => { if (e.target === e.currentTarget) close(); }}>
      <div className="dialog" role="dialog" aria-modal="true" aria-label="転送">
        <div className="route">
          <Dot d={src} /><span>{src?.nickname}</span><Icon name="right" />
          <Dot d={d} /><span>{d.nickname}</span>
          <span className="n num">{n} {unit}</span>
        </div>
        <button ref={first} className="opt" style={vars({ '--oc': `var(--a${d.color % 8})` })} onClick={() => pick(true)}>
          <Icon name="wave" /><span>{fmtLabel(d.default_format)} に変換</span>
        </button>
        <button className="opt" style={vars({ '--oc': `var(--a${(src?.color ?? 0) % 8})` })} onClick={() => pick(false)}>
          <Icon name="send" /><span>そのままの形式で送る{converted(pre) ? <small className="num">{converted(pre)}</small> : null}</span>
        </button>
      </div>
    </div>
  );
}

export type PlWhat = { track_ids?: string[]; album_ids?: string[] };

export function playlistMenu(anchor: HTMLElement, what: PlWhat) {
  popover(anchor, () => {
    const playlists = useS((s) => s.playlists);
    return <>
      {playlists.map((p) => (
        <PopRow key={p.id} lead={<Icon name="list" />} label={p.name} aux={<span className="aux num">{p.count || ''}</span>}
          onClick={async () => { await api('POST', `/playlists/${p.id}/items`, what); toast(p.name); clearSel(); set({ rev: -1 }); syncState(); }} />
      ))}
      {playlists.length ? <div className="sep" /> : null}
      <NameInput placeholder="新しいプレイリスト" onEnter={async (name) => {
        const p = await api('POST', `/devices/${S().dev}/playlists`, { name, ...what });
        closePop(); toast(p.name); clearSel(); setView(`pl:${p.id}`);
      }} />
    </>;
  }, { up: anchor.closest('.actionbar') != null, width: 260 });
}

export function newPlaylist(anchor: HTMLElement) {
  popover(anchor, () => <NameInput placeholder="名前" onEnter={async (name) => {
    const p = await api('POST', `/devices/${S().dev}/playlists`, { name });
    closePop(); setView(`pl:${p.id}`);
  }} />, { width: 232 });
}

function NameInput({ placeholder, onEnter }: { placeholder: string; onEnter: (v: string) => void }) {
  const [v, setV] = useState('');
  return <input placeholder={placeholder} value={v} onChange={(e) => setV(e.target.value)}
    onKeyDown={(e) => { if (e.key === 'Escape') closePop(); if (e.key === 'Enter' && v.trim()) onEnter(v); }} />;
}
