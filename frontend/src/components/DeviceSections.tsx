/* Settings blocks shared by the setup page and the device sheet. */
import { useEffect, useRef, useState } from 'react';
import { Icon } from '../icons';
import { fmtLabel } from '../lib/format';
import type { DeviceConfig } from '../lib/types';
import { api, devById, syncState, useS } from '../store';
import { formatMenu } from './menus';
import { Gh, Line, Seg, Switch } from './ui';

type SetFn = (k: keyof DeviceConfig, v: string | number | boolean) => void;

export function FormatSection({ d, set }: { d: DeviceConfig; set: SetFn }) {
  return (
    <div className="grp"><Gh>保存形式</Gh>
      <Line label="書き込むときの形式">
        <button className={`fmt${d.default_format !== 'keep' ? ' set' : ''}`} style={{ height: 30, fontSize: 13, padding: '0 10px' }}
          onClick={(e) => formatMenu(e.currentTarget, d.default_format, (v) => set('default_format', v))}>
          {fmtLabel(d.default_format)}<Icon name="updown" />
        </button>
      </Line>
      {/* Belongs to the format above: said by indentation, not by a sentence (DESIGN.md §18). */}
      {d.default_format === 'keep' ? null : (
        <div className="nested"><Line label="アップロードしたファイルを既定でこの形式に変換"><Switch on={d.convert_uploads} onChange={(v) => set('convert_uploads', v)} /></Line></div>
      )}
      <Line label="再生できる上限">
        <div className="row-inline" style={{ gap: 6 }}>
          <Seg options={[[0, 'なし'], [44100, '44.1'], [48000, '48'], [96000, '96'], [192000, '192']]} value={d.max_rate || 0} onPick={(v) => set('max_rate', v)} cls="kHz" />
          <Seg options={[[0, 'なし'], [16, '16'], [24, '24']]} value={d.max_bits || 0} onPick={(v) => set('max_bits', v)} cls="bit" />
        </div>
      </Line>
    </div>
  );
}

const TOKENS = ['{albumartist}', '{album}', '{discprefix}', '{track:02}', '{title}', '{artist}', '{year}', '{genre}', '{disc}'];

export function PathSection({ d, set, deviceId }: { d: DeviceConfig; set: SetFn; deviceId: string | null }) {
  const [root, setRoot] = useState(d.music_root);
  const [tpl, setTpl] = useState(d.path_template);
  const [preview, setPreview] = useState<string[]>([]);
  const [moves, setMoves] = useState(0);
  const tplRef = useRef<HTMLInputElement>(null);
  const mounted = useS((s) => !!devById(deviceId, s)?.mounted);
  useEffect(() => {
    const t = setTimeout(async () => {
      const body = { music_root: root, path_template: tpl };
      const r = await api<{ paths: string[] }>('POST', `/devices/${deviceId || '_'}/preview`, body);
      setPreview(r.paths);
      if (deviceId) {
        // How many tracks would move: the number says what a sentence used to (DESIGN.md §18).
        setMoves((await api<{ moves: number }>('POST', `/devices/${deviceId}/reorganize/preview`, body)).moves);
      }
    }, 200);
    return () => clearTimeout(t);
  }, [root, tpl, deviceId]);
  const commit = () => { set('music_root', root); set('path_template', tpl); };
  const onKey = (e: React.KeyboardEvent<HTMLInputElement>) => { if (e.key === 'Enter') e.currentTarget.blur(); };
  return (
    <div className="grp"><Gh>音楽ファイルの置き場所</Gh>
      <div className="path">
        <span className="slash">/</span>
        <input className="root" value={root} spellCheck={false} aria-label="ルート" onKeyDown={onKey}
          onChange={(e) => { setRoot(e.target.value); if (!deviceId) set('music_root', e.target.value); }} onBlur={() => deviceId && root !== d.music_root && commit()} />
        <span className="slash">/</span>
        <input ref={tplRef} className="tpl" value={tpl} spellCheck={false} aria-label="テンプレート" onKeyDown={onKey}
          onChange={(e) => { setTpl(e.target.value); if (!deviceId) set('path_template', e.target.value); }} onBlur={() => deviceId && tpl !== d.path_template && commit()} />
      </div>
      <div className="tokens">{TOKENS.map((tok) => (
        <button key={tok} className="token" onClick={() => {
          const el = tplRef.current!;
          const s = el.selectionStart ?? tpl.length, e = el.selectionEnd ?? s;
          const v = tpl.slice(0, s) + tok + tpl.slice(e);
          setTpl(v); set('path_template', v);
          requestAnimationFrame(() => { el.focus(); el.setSelectionRange(s + tok.length, s + tok.length); });
        }}>{tok}</button>
      ))}</div>
      <div className="preview">{preview.map((p, i) => <div key={i}><span className="root">/</span>{p}</div>)}</div>
      {deviceId ? (
        <div style={{ marginTop: 12 }}>
          <Line label="すべての曲を現在のフォルダ構造にそろえる">
            <button className="btn outline" disabled={!moves || !mounted}
              onClick={async () => { await api('POST', `/devices/${deviceId}/reorganize`); syncState(); }}>
              <Icon name="folders" />そろえる<span className="num moves">{moves || ''}</span>
            </button>
          </Line>
        </div>
      ) : null}
    </div>
  );
}

/* One entry exactly as it would be written, for the current settings (DESIGN.md §18). */
function playlistEntry(d: DeviceConfig, path: string) {
  let rel;
  if (d.playlist_paths === 'absolute') rel = `/${path}`;
  else {
    const dir = (d.playlist_dir || '').split('/').filter(Boolean);
    const parts = path.split('/');
    let i = 0;
    while (i < dir.length && i < parts.length - 1 && dir[i].toLowerCase() === parts[i].toLowerCase()) i++;
    rel = [...Array(dir.length - i).fill('..'), ...parts.slice(i)].join('/');
  }
  return d.playlist_sep === '\\' ? rel.replaceAll('/', '\\') : rel;
}

export function PlaylistSection({ d, set, deviceId }: { d: DeviceConfig; set: SetFn; deviceId: string | null }) {
  const [dir, setDir] = useState(d.playlist_dir);
  const [sample, setSample] = useState<string | null>(null);
  useEffect(() => setDir(d.playlist_dir), [d.playlist_dir]);
  useEffect(() => {
    api<{ paths: string[] }>('POST', `/devices/${deviceId || '_'}/preview`, { music_root: d.music_root, path_template: d.path_template })
      .then((r) => setSample(r.paths[0] ?? null)).catch(() => {});
  }, [deviceId, d.music_root, d.path_template]);
  const enc = ({ 'utf-8': 'UTF-8', 'utf-8-sig': 'UTF-8 BOM', cp932: 'Shift_JIS' } as Record<string, string>)[d.playlist_enc];
  return (
    <div className="grp"><Gh>プレイリストの書き方</Gh>
      <div className="path">
        <span className="slash">/</span>
        <input className="tpl" value={dir} spellCheck={false} aria-label="プレイリストのフォルダ"
          onChange={(e) => setDir(e.target.value)} onBlur={() => dir !== d.playlist_dir && set('playlist_dir', dir)}
          onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />
        <span className="slash" style={{ paddingRight: 8 }}>/*.{d.playlist_ext}</span>
      </div>
      <div style={{ marginTop: 8 }}>
        <Line label="拡張子"><Seg options={[['m3u8', '.m3u8'], ['m3u', '.m3u']]} value={d.playlist_ext} onPick={(v) => set('playlist_ext', v)} /></Line>
        <Line label="文字コード"><Seg options={[['utf-8', 'UTF-8'], ['utf-8-sig', 'UTF-8 BOM'], ['cp932', 'Shift_JIS']]} value={d.playlist_enc} onPick={(v) => set('playlist_enc', v)} /></Line>
        <Line label="パス"><Seg options={[['relative', '相対'], ['absolute', '絶対']]} value={d.playlist_paths} onPick={(v) => set('playlist_paths', v)} /></Line>
        <Line label="区切り"><Seg options={[['/', '/'], ['\\', '\\']]} value={d.playlist_sep} onPick={(v) => set('playlist_sep', v)} /></Line>
      </div>
      {sample != null ? (
        <div className="preview">
          <div className="root">/{[dir, `*.${d.playlist_ext}`].filter(Boolean).join('/')} · {enc} · CRLF</div>
          <div>{playlistEntry({ ...d, playlist_dir: dir }, sample)}</div>
        </div>
      ) : <div className="preview" />}
    </div>
  );
}
