/* Small shared controls. Class names are the ones styles.css and DESIGN.md use. */
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import { Icon } from '../icons';
import { artSrc, devColor, vars } from '../lib/format';
import type { Device } from '../lib/types';
import { dotCls } from '../store';

type BtnProps = { disabled?: boolean; style?: CSSProperties; id?: string };

export function TipBtn({ icon, title, onClick, cls = 'icon-btn', ...rest }:
  { icon: string; title: string; onClick?: (e: React.MouseEvent<HTMLButtonElement>) => void; cls?: string } & BtnProps) {
  return <button className={cls} title={title} aria-label={title} onClick={onClick} {...rest}><Icon name={icon} /></button>;
}

export function Dot({ d, big = false, color }: { d: Device | null | undefined; big?: boolean; color?: string }) {
  const c = color ?? devColor(d);
  return <span className={`${big ? 'big ' : ''}${dotCls(d)}`} style={vars({ '--c': c })} />;
}

export const SmallDot = ({ d, mr = 6 }: { d: Device; mr?: number }) => (
  <span className="dot" style={{ width: 6, height: 6, display: 'inline-block', marginRight: mr, ...vars({ '--c': devColor(d) }) }} />
);

export function Cover({ art, kind = 'thumb' }: { art?: string | null; kind?: 'thumb' | 'cover' }) {
  return art ? <img src={artSrc(art, kind)} alt="" loading="lazy" draggable={false} />
    : <div className="placeholder-art"><Icon name="disc" /></div>;
}

export function Mosaic({ keys }: { keys: (string | null | undefined)[] }) {
  const ks = [...new Set(keys.filter(Boolean) as string[])].slice(0, 4);
  if (ks.length < 4) {
    return <div className="mosaic one">{ks[0] ? <img src={artSrc(ks[0])} alt="" /> : <div className="placeholder-art"><Icon name="list" /></div>}</div>;
  }
  return <div className="mosaic">{ks.map((k) => <img key={k} src={artSrc(k)} alt="" />)}</div>;
}

/* Two-step destructive action (DESIGN.md §7): the first press arms, the second commits. */
export function Arm({ onCommit, className = 'icon-btn danger', title, icon, children, disabled, ms = 2600 }:
  { onCommit: () => unknown; className?: string; title: string; icon?: string; children?: ReactNode; disabled?: boolean; ms?: number }) {
  const [armed, setArmed] = useState(false);
  const t = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(t.current), []);
  return (
    <button className={`${className}${armed ? ' armed' : ''}`} title={title} aria-label={title} disabled={disabled}
      onClick={() => {
        clearTimeout(t.current);
        if (armed) { setArmed(false); onCommit(); return; }
        setArmed(true);
        t.current = setTimeout(() => setArmed(false), ms);
      }}>
      {icon ? <Icon name={icon} /> : null}{children}
    </button>
  );
}

/* Inline editable text (DESIGN.md §9). Saves when it loses focus with a change; Enter commits, Esc reverts. */
export function Ed({ value, placeholder, cls = '', save, onInput, autoFocus, ...rest }: {
  value: string | number | null | undefined; placeholder: string; cls?: string; save: (v: string) => unknown;
  onInput?: (v: string) => void; autoFocus?: boolean; style?: CSSProperties; inputMode?: 'numeric'; title?: string;
}) {
  const initial = value == null ? '' : String(value);
  const [v, setV] = useState(initial);
  const orig = useRef(initial);
  const focused = useRef(false);
  const ref = useRef<HTMLInputElement>(null);
  // A new value from the server shows, unless the field is being typed in.
  useEffect(() => { if (!focused.current) { setV(initial); orig.current = initial; } }, [initial]);
  useEffect(() => { if (autoFocus) { ref.current?.focus(); ref.current?.select(); } }, [autoFocus]);
  return (
    <input ref={ref} className={`ed ${cls}`.trim()} value={v} placeholder={placeholder} spellCheck={false} aria-label={placeholder} {...rest}
      onFocus={() => (focused.current = true)}
      onChange={(e) => { setV(e.target.value); onInput?.(e.target.value); }}
      onKeyDown={(e) => {
        if (e.key === 'Enter') e.currentTarget.blur();
        if (e.key === 'Escape') { setV(orig.current); e.stopPropagation(); const el = e.currentTarget; setTimeout(() => el.blur()); }
      }}
      onBlur={async (e) => {
        focused.current = false;
        const nv = e.currentTarget.value;
        if (nv === orig.current) return;
        try { await save(nv); orig.current = nv; } catch { setV(orig.current); }
      }} />
  );
}

export function Switch({ on, onChange }: { on: boolean; onChange: (v: boolean) => void }) {
  const [v, setV] = useState(!!on);
  useEffect(() => setV(!!on), [on]);
  return <button className="switch" role="switch" aria-checked={v} onClick={() => { setV(!v); onChange(!v); }}><span className="tr2" /></button>;
}

export function Seg<T extends string | number>({ options, value, onPick, cls = '' }:
  { options: [T, ReactNode, string?][]; value: T; onPick: (v: T) => void; cls?: string }) {
  const [v, setV] = useState(value);
  useEffect(() => setV(value), [value]);
  return (
    <div className={`seg ${cls}`.trim()} role="radiogroup">
      {options.map(([ov, label, title]) => (
        <button key={String(ov)} aria-pressed={ov === v} title={title || ''} aria-label={title || String(ov)} data-v={String(ov)}
          onClick={() => { setV(ov); onPick(ov); }}>{label}</button>
      ))}
    </div>
  );
}

export const Gh = ({ children }: { children: ReactNode }) => <div className="gh">{children}</div>;
export const Line = ({ label, hint, children }: { label: ReactNode; hint?: ReactNode; children?: ReactNode }) => (
  <div className="line"><div className="l">{label}{hint ? <small>{hint}</small> : null}</div>{children}</div>
);
export const Facts = ({ children }: { children: ReactNode }) => <div className="facts">{children}</div>;
export const Sep = ({ c = '·' }: { c?: string }) => <span className="sep">{c}</span>;
