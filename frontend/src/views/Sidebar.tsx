import { Icon } from '../icons';
import { gb, num, slotName } from '../lib/format';
import type { Device } from '../lib/types';
import { PopRow } from '../components/menus';
import { Dot, SmallDot, TipBtn } from '../components/ui';
import {
  api, candidates, cdJob, connected, devById, devJobs, isLib, mount, openSettings, popover, setDev, setView, syncState, unmount, useCur, useS,
} from '../store';
import { artistGroups } from './Facet';
import { openDevice } from '../sheets/DeviceSheet';

function CapBar({ d }: { d: Device }) {
  if (!d.usage?.total) return null;
  const pct = Math.min(100, (d.usage.used / d.usage.total) * 100);
  return <div className="cap" style={{ color: pct > 95 ? 'var(--danger)' : `var(--d${d.color % 8})` }}><i style={{ width: `${pct}%` }} /></div>;
}

/* Used of total, and how many songs: the two numbers you check before adding more. */
function UsageLine({ d }: { d: Device }) {
  const jobs = useS((s) => s.jobs);
  const busy = devJobs(d.id!, { jobs, devices: [], dev: null }).find((j) => j.kind === 'scan');
  if (busy) return <span className="num">↻ {Math.round(busy.progress * 100)}%</span>;
  if (!d.mounted) return <span>未マウント</span>;
  const u = d.usage;
  // Used space only; the hairline below shows how full, the settings show the total.
  return <>
    <span className="num">{num(d.track_count)} 曲</span>
    {u ? <><span className="sep">·</span><span className="num" title={`${gb(u.used)} / ${gb(u.total)}`}>{gb(u.used)}</span></> : null}
  </>;
}

function DeviceMenu() {
  const devices = useS((s) => s.devices);
  const dev = useS((s) => s.dev);
  const st = { devices, dev, jobs: [] };
  const reg = connected(st);
  const cand = candidates(st).sort((a, b) => Number(b.likely_dap) - Number(a.likely_dap))   // stable: a body's volumes stay in order;
  const d = useCur();
  return <>
    {reg.map((x) => (
      <PopRow key={x.id} lead={<Dot d={x} />} label={x.nickname}
        aux={x.id === dev ? <Icon name="check" /> : <span className="aux num">{x.mounted && x.usage ? gb(x.usage.free) : '未マウント'}</span>}
        onClick={() => { setDev(x.id); if (!isLib()) setView('albums'); }} />
    ))}
    {cand.length ? <>
      {reg.length ? <div className="sep" /> : null}
      {cand.map((x) => (
        <PopRow key={x.key} className="row new" lead={<span className="dot new" />} label={<>{[x.vendor, x.model].filter(Boolean).join(' ') || x.label || 'USB'}<span className="faint slot">{slotName(x)}</span></>}
          aux={<Icon name="right" />} onClick={() => setView(`setup:${x.key}`)} />
      ))}
    </> : null}
    {d ? <><div className="sep" /><PopRow lead={<Icon name="sliders" />} label={`${d.nickname} の設定`} onClick={() => openDevice(d.id!)} /></> : null}
    {!reg.length && !cand.length ? <div className="row" style={{ color: 'var(--fg-faint)' }}><span className="dot off" />USB で DAP を接続してください</div> : null}
  </>;
}

const openMenu = (e: React.MouseEvent<HTMLButtonElement>) => popover(e.currentTarget.parentElement!, DeviceMenu, { width: 272 });

function Switcher() {
  const d = useCur();
  const view = useS((s) => s.view);
  const setup = useS((s) => s.setup);
  const n = useS((s) => s.devices.filter((x) => !x.registered).length);
  if (view.startsWith('setup:') && setup) {
    // Setting up a new DAP: the switcher already shows it, in the colour being chosen.
    return (
      <div className="switch-dev">
        <button className="trigger" aria-haspopup="menu" aria-expanded="false" onClick={openMenu}>
          <span className="dot new" style={{ borderColor: `var(--d${setup.color})` }} />
          <span className="who"><div className="nm">{setup.nickname || 'DAP'}</div><div className="meta"><span>初期設定</span></div></span>
          <Icon name="updown" cls="chev" />
        </button>
      </div>
    );
  }
  if (!d) {
    // No DAP: the switcher still sits here, faint, and opens to show what is plugged in.
    return (
      <div className="switch-dev none">
        <button className="trigger" aria-haspopup="menu" aria-expanded="false" onClick={openMenu}>
          <span className="dot off" />
          <span className="who"><div className="nm">{n ? '新しい DAP' : 'DAP なし'}</div><div className="meta">{n ? <span>{n} 台が接続中</span> : null}</div></span>
          <Icon name="updown" cls="chev" />
        </button>
      </div>
    );
  }
  return (
    <div className="switch-dev">
      <button className="trigger" aria-haspopup="menu" aria-expanded="false" onClick={openMenu}>
        <Dot d={d} />
        <span className="who"><div className="nm">{d.nickname || d.model}</div><div className="meta"><UsageLine d={d} /></div><CapBar d={d} /></span>
        <Icon name="updown" cls="chev" />
      </button>
      {/* The eject position remounts when unmounted: same place, opposite action. */}
      {d.mounted ? <TipBtn icon="eject" title="取り外す" onClick={() => unmount(d)} /> : <TipBtn icon="plug" title="マウント" onClick={() => mount(d)} />}
    </div>
  );
}

function NavItem({ icon, label, view, count, enabled = true, spin }:
  { icon: string; label: string; view: string; count?: number | string; enabled?: boolean; spin?: boolean }) {
  const cur = useS((s) => s.view);
  const on = enabled && (cur === view || (view === 'playlists' && cur.startsWith('pl:')));
  return (
    <button className="item" aria-current={on ? 'true' : 'false'} disabled={!enabled} onClick={() => setView(view)}>
      <Icon name={icon} cls={spin ? 'spin' : ''} /><span className="name">{label}</span><span className="count num">{count || ''}</span>
    </button>
  );
}

function Jobs() {
  const jobs = useS((s) => s.jobs);
  const devices = useS((s) => s.devices);
  const now = Date.now() / 1000;
  const list = jobs.filter((j) => !j.cancelled && (j.state !== 'done' || now - (j.finished || now) < 4));
  if (!list.length) return null;
  const label: Record<string, string> = { scan: '読み込み', transfer: '転送', write: '書き込み', rip: '取り込み', convert: '変換', reorganize: 'フォルダの整理', measure: '音量', backup: 'バックアップ', restore: '書き戻し' };
  const st = { devices, dev: null, jobs };
  return (
    <div className="jobs">{list.map((j) => {
      const d = devById(j.device_id || j.lane, st);
      const src = devById(j.source_id, st);
      return (
        <div key={j.id} className={`job ${j.state}`} title={j.error || ''}>
          {/* A transfer shows two dots: from → to, in device colours. */}
          <span className="t">{src ? <SmallDot d={src} mr={2} /> : null}{d ? <SmallDot d={d} /> : null}
            {j.kind === 'convert' || j.kind === 'reorganize' || j.kind === 'measure' ? `${label[j.kind]} ${j.title || ''}` : (j.title || label[j.kind] || '')}</span>
          {j.state === 'error'
            ? <TipBtn icon="x" title="閉じる" onClick={() => api('DELETE', `/jobs/${j.id}`).then(syncState)} />
            : j.state === 'done' ? <span style={{ color: 'var(--ok)', display: 'flex' }}><Icon name="check" /></span>
              : <span className="num">{Math.round(j.progress * 100)}</span>}
          <div className="bar"><i style={{ width: `${j.progress * 100}%` }} /></div>
        </div>
      );
    })}</div>
  );
}

export function Sidebar() {
  const d = useCur();
  const albums = useS((s) => s.albums);
  const playlists = useS((s) => s.playlists.length);
  const tray = useS((s) => s.trayCount + s.uploads.length);
  const cd = useS((s) => s.cd);
  const cdEdit = useS((s) => s.cdEdit);
  const ripping = useS((s) => !!cdJob(s));
  const artists = artistGroups(albums).size;
  const genres = new Set(albums.map((a) => a.genre).filter(Boolean)).size;
  const cdTitle = cdEdit?.over?.title || cd.releases?.[cdEdit?.rel ?? 0]?.title || '';
  return (
    <aside className="side">
      <Switcher />
      <nav className="nav">
        <NavItem icon="library" label="アルバム" view="albums" count={d ? albums.length : ''} enabled={!!d} />
        <NavItem icon="person" label="アーティスト" view="artists" count={d ? artists : ''} enabled={!!d} />
        <NavItem icon="note" label="曲" view="songs" count={d ? d.track_count : ''} enabled={!!d} />
        <NavItem icon="tag" label="ジャンル" view="genres" count={d ? genres : ''} enabled={!!d} />
        <NavItem icon="list" label="プレイリスト" view="playlists" count={d ? playlists : ''} enabled={!!d} />
      </nav>
      <nav className="nav">
        <NavItem icon="tray" label="トレイ" view="tray" count={tray} />
        {cd.drive ? <NavItem icon="disc" spin={ripping} label={cd.state === 'disc' ? (cdTitle || 'CD') : 'CD'} view="cd" count={cd.tracks ? cd.tracks.length : ''} /> : null}
      </nav>
      <div className="spacer" />
      <Jobs />
      <div className="side-foot"><TipBtn icon="gear" title="設定" onClick={openSettings} cls="icon-btn lg" /></div>
    </aside>
  );
}
