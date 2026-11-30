/* The top bar, the selection action bar, the toast and the drop overlay. */
import { useEffect, useRef, useState } from 'react';
import { Icon } from '../icons';
import { formatMenu, playlistMenu, transferMenu } from '../components/menus';
import { Arm, Dot, TipBtn } from '../components/ui';
import { api, clearSel, isLib, mount, S, setQuery, syncState, useCur, useLive, useS } from '../store';
import { pickFiles } from '../upload';

export function TopBar() {
  const d = useCur();
  const view = useS((s) => s.view);
  const q = useS((s) => s.q);
  const trayN = useS((s) => s.trayList.length);
  const live = useLive();
  const searchable = isLib(view) && !!d && view !== 'playlists';
  return (
    <div className="bar-top">
      <label className="search" style={{ visibility: searchable ? 'visible' : 'hidden' }}>
        <Icon name="search" />
        <input type="search" placeholder="/" aria-label="検索" value={q} onChange={(e) => setQuery(e.target.value)} />
      </label>
      <div className="spacer" />
      {d && !d.mounted && isLib(view) ? (
        <span className="away"><Dot d={d} />未マウント · 閲覧のみ
          <button className="btn outline" style={{ height: 28, marginLeft: 6 }} onClick={() => mount(d)}><Icon name="plug" />マウント</button>
        </span>
      ) : null}
      {view === 'tray' && trayN > 1 && live ? (
        <button className="btn outline" onClick={async () => { for (const a of S().trayList) await api('POST', `/tray/${a.id}/commit`, { device: S().dev }); syncState(); }}>
          <Icon name="down" />すべて書き込む
        </button>
      ) : null}
      <button className="btn primary square" title="ファイルを追加" aria-label="ファイルを追加" onClick={(e) => pickFiles(e.shiftKey)}><Icon name="plus" /></button>
    </div>
  );
}

export function ActionBar() {
  const sel = useS((s) => s.sel);
  const kind = useS((s) => s.selKind);
  const view = useS((s) => s.view);
  const live = useLive();
  const show = sel.size > 0 && ['albums', 'artists', 'genres', 'songs'].includes(view);
  const ids = [...sel];
  const tracks = kind === 'track';
  const what = tracks ? { tracks: ids } : { albums: ids };
  const plWhat = tracks ? { track_ids: ids } : { album_ids: ids };
  return (
    <div className={`actionbar${show ? ' on' : ''}`}>
      {show ? <>
        <span className="n num">{sel.size}</span>
        <button className="btn go" disabled={!live} onClick={(e) => transferMenu(e.currentTarget, what)}><Icon name="send" />転送</button>
        <button className="btn" disabled={!live} onClick={(e) => playlistMenu(e.currentTarget, plWhat)}><Icon name="listPlus" />プレイリスト</button>
        <button className="btn" disabled={!live} onClick={(e) => formatMenu(e.currentTarget, '', async (spec) => {
          for (const id of ids) await api('POST', tracks ? `/tracks/${id}/convert` : `/albums/${id}/convert`, { format: spec });
          clearSel(); syncState();
        }, { keep: false })}><Icon name="wave" />形式</button>
        <span className="div" />
        <Arm className="icon-btn" title="デバイスから削除" icon="trash" disabled={!live} onCommit={async () => {
          if (tracks) for (const id of ids) await api('DELETE', `/tracks/${id}`);
          else await api('POST', '/albums/delete', { ids });
          clearSel(); syncState();
        }} />
        <TipBtn icon="x" title="選択を解除" onClick={clearSel} />
      </> : null}
    </div>
  );
}

export function Toast() {
  const t = useS((s) => s.toast);
  const [show, setShow] = useState(false);
  useEffect(() => {
    if (!t) return;
    setShow(true);
    const id = setTimeout(() => setShow(false), t.err ? 6000 : 2400);
    return () => clearTimeout(id);
  }, [t]);
  return (
    <div className={`toast${show ? ' show' : ''}${t?.err ? ' err' : ''}`} role="status">
      {t ? <><Icon name={t.err ? 'alert' : 'check'} /><span>{t.msg}</span></> : null}
    </div>
  );
}

export function Dialog() {
  const D = useS((s) => s.dialog);
  return D ? <D /> : null;
}

/** Keeps the last content while the sheet slides away, so it does not go blank mid-motion. */
export function useLatch<T>(v: T | null): T | null {
  const last = useRef(v);
  if (v) last.current = v;
  return v ?? last.current;
}
