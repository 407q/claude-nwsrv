import { Icon } from '../icons';
import { ago, devColor, gb, num, slotName, vars } from '../lib/format';
import type { Device, DeviceConfig } from '../lib/types';
import { FormatSection, PathSection, PlaylistSection } from '../components/DeviceSections';
import { PlayableSection } from '../components/PlayableSection';
import { Arm, Dot, Ed, Gh, Line, Switch } from '../components/ui';
import { api, closeSheet, devById, mount, openSheet, set, syncState, unmount, useS } from '../store';
import { SheetBody } from './AlbumSheet';

export const openDevice = (id: string) => openSheet({ type: 'device', id });

export function DeviceSheet({ id }: { id: string }) {
  const d = useS((s) => devById(id, s));
  if (!d) { queueMicrotask(closeSheet); return null; }
  const c = devColor(d);
  const patch = async (body: object) => { await api('PATCH', `/devices/${d.id}`, body); await syncState(); };
  const setK = (k: keyof DeviceConfig, v: unknown) => patch({ [k]: v });
  const u = d.usage;
  return (
    <SheetBody foot={<>
      <Arm title="登録を解除" icon="trash" onCommit={async () => { await api('DELETE', `/devices/${d.id}`); closeSheet(); set({ dev: null, rev: -1 }); syncState(); }} />
      <div className="spacer" />
      <span>{!d.connected ? null : d.mounted
        ? <button className="btn outline" onClick={() => unmount(d)}><Icon name="eject" />取り外す</button>
        : <button className="btn primary" onClick={() => mount(d)}><Icon name="plug" />マウント</button>}</span>
    </>}>
      <div className="settings">
        <div className="grp">
          <div className="dhead" style={vars({ '--c': c })}>
            <Dot d={d} big />
            <div>
              <Ed value={d.nickname} placeholder={d.model || 'DAP'} cls="h1" save={(v) => patch({ nickname: v })} />
              <div className="sub">{[d.vendor, d.model].filter(Boolean).join(' ')}
                <span className="faint num">{d.connected ? `  ${[slotName(d), d.fstype, d.label].filter(Boolean).join(' · ')}` : `  ${ago(d.last_seen)}`}</span></div>
            </div>
          </div>
          <div className="section" style={vars({ '--c': c })}>
            {u ? <>
              <div className="capbar"><i style={{ width: `${(u.used / u.total) * 100}%` }} /></div>
              <div className="caprow num"><span>{gb(u.used)} · {num(d.track_count)} 曲</span><span>空き {gb(u.free)}</span></div>
            </> : <div className="capbar" />}
          </div>
          <div className="section swatches">{Array.from({ length: 8 }, (_, i) => (
            <button key={i} className="sw" style={vars({ '--c': `var(--d${i})` })} aria-pressed={d.color === i} aria-label={`色 ${i + 1}`} onClick={() => patch({ color: i })} />
          ))}</div>
        </div>
        <PlayableSection d={d} set={patch} />
        <FormatSection d={d} set={setK} />
        <PathSection d={d} set={setK} deviceId={d.id} />
        <PlaylistSection d={d} set={setK} deviceId={d.id} />
        <MeasureSection d={d} />
        <div className="grp"><Gh>接続</Gh>
          <Line label="接続したら自動でマウント"><Switch on={d.automount} onChange={(v) => patch({ automount: v })} /></Line>
          <Line label="中身を読み直す" hint={<span className="num">{`${num(d.album_count)} アルバム · ${num(d.track_count)} 曲${d.scanned_at ? ` · ${ago(d.scanned_at)}` : ''}`}</span>}>
            <button className="btn outline" disabled={!d.mounted} onClick={async () => { await api('POST', `/devices/${d.id}/scan`); syncState(); }}><Icon name="sync" />読み直す</button>
          </Line>
        </div>
      </div>
    </SheetBody>
  );
}

/* Tracks that came with no loudness value. The number is what is left; stopping keeps what is done (DESIGN.md §15). */
function MeasureSection({ d }: { d: Device }) {
  const job = useS((s) => s.jobs.find((j) => j.kind === 'measure' && j.device_id === d.id && (j.state === 'running' || j.state === 'queued')));
  return (
    <div className="grp"><Gh>音量</Gh>
      <Line label="測っていない曲の音量を測る" hint="ReplayGain のタグだけを書きます。音は変わりません">
        {job
          ? <button className="btn outline" onClick={async () => { await api('DELETE', `/devices/${d.id}/measure`); syncState(); }}>
            <Icon name="x" />やめる<span className="num">{Math.round(job.progress * 100)}%</span></button>
          : <button className="btn outline" disabled={!d.mounted || !d.unmeasured} onClick={async () => { await api('POST', `/devices/${d.id}/measure`); syncState(); }}>
            <Icon name="wave" />測る<span className="num moves">{d.unmeasured || ''}</span></button>}
      </Line>
    </div>
  );
}
