/* Pages outside the library: no DAP, setting up a new one, the tray, the CD. */
import { Icon } from '../icons';
import { fmtLabel, gb, mmss, slotName, vars } from '../lib/format';
import type { DeviceConfig, TrayAlbum } from '../lib/types';
import { FormatSection, PathSection, PlaylistSection } from '../components/DeviceSections';
import { PlayableSection } from '../components/PlayableSection';
import { formatMenu } from '../components/menus';
import { Arm, Cover, Ed } from '../components/ui';
import {
  api, candidates, cdJob, closeSheet, cur, openSheet, openTrayAlbum, S, set, setDev, setView, syncState, useCur, useLive, useS,
  type CdEdit,
} from '../store';
import { pickFiles } from '../upload';
import { ArtSearch } from '../sheets/ArtSearch';

/* No DAP connected: say so plainly, and offer what can still be done (DESIGN.md §16). */
export function NoDevice() {
  const devices = useS((s) => s.devices);
  const cands = candidates({ devices, dev: null, jobs: [] });
  const drive = useS((s) => s.cd.drive);
  return (
    <div className="state">
      <div className="mark"><Icon name="usb" /></div>
      <h2>{cands.length ? '新しい DAP が見つかりました' : 'DAP が接続されていません'}</h2>
      {cands.length ? (
        <div className="cands">{cands.map((c) => (
          <button key={c.key} className="cand" onClick={() => setView(`setup:${c.key}`)}>
            <span className="dot new" />
            <span><div className="t">{[c.vendor, c.model].filter(Boolean).join(' ') || c.label || 'USB'}<span className="faint slot">{slotName(c)}</span></div>
              <div className="s num">{[c.fstype, c.label, c.size ? gb(c.size) : ''].filter(Boolean).join(' · ')}</div></span>
            <Icon name="right" />
          </button>
        ))}</div>
      ) : null}
      <div className="acts">
        <button className="btn outline" onClick={() => setView('tray')}><Icon name="tray" />トレイ</button>
        {drive ? <button className="btn outline" onClick={() => setView('cd')}><Icon name="disc" />CD</button> : null}
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- setup a new DAP */
export function Setup({ k }: { k: string }) {
  const c = useS((s) => s.devices.find((d) => d.key === k));
  const s = useS((st) => st.setup);
  if (!c || !s || s.key !== k) return null;
  const upd = (patch: object) => set({ setup: { ...S().setup!, ...patch } });
  const setK = (key: keyof DeviceConfig, v: unknown) => upd({ [key]: v });
  return (
    <div className="setup">
      <div className="settings">
        <div className="grp">
          <div className="dhead" style={vars({ '--c': `var(--d${s.color})` })}>
            <span className="big dot" style={vars({ '--c': `var(--d${s.color})` })} />
            <div>
              <input className="ed h1" value={s.nickname} placeholder="DAP" spellCheck={false} aria-label="名前" autoFocus
                onChange={(e) => upd({ nickname: e.target.value })} />
              <div className="sub">{[c.vendor, c.model].filter(Boolean).join(' ')}
                <span className="faint num">{`  ${[slotName(c), c.fstype, c.label, c.size ? gb(c.size) : ''].filter(Boolean).join(' · ')}`}</span></div>
              {s.twin ? <div className="sub twin"><Icon name="check" />{s.twin} と同じ設定</div> : null}
            </div>
          </div>
          <div className="section swatches">{Array.from({ length: 8 }, (_, i) => (
            <button key={i} className="sw" style={vars({ '--c': `var(--d${i})` })} aria-pressed={s.color === i} aria-label={`色 ${i + 1}`} onClick={() => upd({ color: i })} />
          ))}</div>
        </div>
        <PlayableSection d={s} set={upd} />
        <FormatSection d={s} set={setK} />
        <PathSection d={s} set={setK} deviceId={null} />
        <PlaylistSection d={s} set={setK} deviceId={null} />
      </div>
      <div className="go">
        <button className="btn primary" onClick={async () => {
          const r = await api('POST', '/devices', { ...S().setup, nickname: S().setup!.nickname || 'DAP' });
          set({ setup: null, dev: null });
          await syncState();
          setDev(r.id); setView('albums');
        }}><span>このデバイスで始める</span><Icon name="right" /></button>
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- tray (the upload UI) */
export function trayFormat(a: { id?: string; format?: string }) {
  const d = cur();
  // The server's answer when there is one: it knows which files the DAP cannot play as they are.
  const plan = d && S().trayList.find((t) => t.id === a.id)?.plan;
  if (plan?.length) return plan.map(fmtLabel).join(' + ');
  const auto = d ? (d.convert_uploads ? fmtLabel(d.default_format) : 'そのまま') : '—';
  return a.format && a.format !== 'auto' ? fmtLabel(a.format) : auto;
}

export function FmtChip({ a, onPick }: { a: { id: string; format?: string }; onPick: (v: string) => void }) {
  const d = useCur();
  useS((s) => s.trayList);
  const explicit = a.format && a.format !== 'auto';
  return (
    <button className={`fmt${explicit ? ' set' : ''}`} title="形式" onClick={(e) => {
      e.stopPropagation();
      formatMenu(e.currentTarget, a.format || 'auto', onPick,
        { auto: d ? (d.convert_uploads ? `${d.nickname}: ${fmtLabel(d.default_format)}` : `${d.nickname}: そのまま`) : 'デバイスに従う', can: d?.playable });
    }}>
      {explicit ? null : <span className="from">既定</span>}{trayFormat(a)}
    </button>
  );
}

export function WriteBtn({ a, busy, after }: { a: { id: string }; busy?: boolean; after?: () => void }) {
  const d = useCur();
  const live = useLive();
  return (
    <button className="btn primary" disabled={!live || busy} title={d ? `${d.nickname} に書き込む` : 'DAP が接続されていません'}
      onClick={async () => { after?.(); await api('POST', `/tray/${a.id}/commit`, { device: S().dev }); syncState(); }}>
      <Icon name="down" />{d ? `${d.nickname} に書き込む` : '書き込む'}
    </button>
  );
}

export function TrayView() {
  const list = useS((s) => s.trayList);
  const uploads = useS((s) => s.uploads);
  const jobs = useS((s) => s.jobs);
  const d = useCur();
  const empty = !list.length && !uploads.length;
  return (
    <div className="page tray-page">
      {/* Two visible ways to pick, instead of a modifier key to remember (DESIGN.md §18). */}
      <div className={`drop-big${empty ? ' tall' : ''}`} onClick={(e) => { if (!(e.target as Element).closest('button')) pickFiles(); }}>
        <Icon name="upload" />
        <div className="big">ファイルやフォルダをドロップ</div>
        <div className="acts">
          <button className="btn outline" onClick={() => pickFiles(false)}><Icon name="note" />ファイル</button>
          <button className="btn outline" onClick={() => pickFiles(true)}><Icon name="folders" />フォルダ</button>
        </div>
      </div>
      {!d && list.length ? <div className="away" style={{ marginTop: 16 }}><span className="dot off" />書き込むには DAP を接続してください</div> : null}
      <div className="tlist">
        {uploads.map((u) => (
          <div key={u.id} className="trow uploading">
            <div className="cv"><Icon name="upload" cls="pulse" /></div>
            <div><div className="t">{u.name}</div><div className="a num">{u.count} · {gb(u.bytes)}</div>
              <div className="bar"><i style={{ width: `${u.progress * 100}%` }} /></div></div>
            <span /><span />
          </div>
        ))}
        {list.map((a: TrayAlbum) => {
          const job = jobs.find((j) => j.stage_id === a.id && (j.state === 'running' || j.state === 'queued'));
          const writing = !!job && job.kind !== 'measure';   // measuring does not have to end first
          return (
            <div key={a.id} className="trow" role="button" tabIndex={0} onClick={(e) => { if (!(e.target as Element).closest('button')) openTrayAlbum(a.id); }}>
              <div className="cv"><Cover art={a.art} /></div>
              <div style={{ minWidth: 0 }}>
                <div className="t">{a.title || '—'}</div><div className="a">{a.display_artist}</div>
                <div className="facts">
                  <span className="num">{a.track_count}</span><span className="sep">·</span><span className="num">{mmss(a.duration)}</span>
                  <span className="sep">·</span><span className="num">{gb(a.size)}</span>{a.source === 'cd' ? <span className="tag">CD</span> : null}
                  <span className="sep">→</span>
                  <FmtChip a={a} onPick={async (v) => { await api('PATCH', `/tray/${a.id}`, { format: v }); set({ rev: -1 }); syncState(); }} />
                </div>
                {job ? <div className="bar"><i style={{ width: `${job.progress * 100}%` }} /></div> : null}
              </div>
              <Arm title="トレイから捨てる" icon="trash" onCommit={async () => { await api('DELETE', `/tray/${a.id}`); syncState(); }} />
              <WriteBtn a={a} busy={writing} />
            </div>
          );
        })}
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- CD */
function useCdEdit(): CdEdit | null {
  const cd = useS((s) => s.cd);
  const e = useS((s) => s.cdEdit);
  if (cd.state !== 'disc') return null;
  if (!e || e.discid !== cd.discid) {
    const fresh = { discid: cd.discid, rel: 0, over: {}, tracks: {}, looked: cd.releases != null };
    queueMicrotask(() => set({ cdEdit: fresh }));
    return fresh;
  }
  return e;
}
const editCd = (patch: Partial<CdEdit>) => set({ cdEdit: { ...S().cdEdit!, ...patch } });

export function cdMeta(e: CdEdit) {
  const cd = S().cd;
  const r = cd.releases?.[e.rel];
  const v = (k: 'title' | 'artist' | 'year' | 'genre') => (k in e.over ? e.over[k] : r?.[k] || '');
  return {
    title: v('title'), artist: v('artist'), year: v('year'), genre: v('genre'),
    disc: r?.disc || 1, release_id: r?.release_id || '', art_url: 'art_url' in e.over ? e.over.art_url : r?.art_full || '',
    art_preview: 'art_url' in e.over ? e.over.art_url : r?.art || '',
    tracks: (cd.tracks || []).map((t, i) => ({
      title: e.tracks[i]?.title ?? r?.tracks?.[i]?.title ?? '',
      artist: e.tracks[i]?.artist ?? r?.tracks?.[i]?.artist ?? '',
      duration: t.duration,
    })),
  };
}

/* No disc / tray open / loading / ripping / ready: each state gets its own page (DESIGN.md §16). */
export function CdPage() {
  const cd = useS((s) => s.cd);
  const job = useS((s) => cdJob(s));
  const e = useCdEdit();
  if (cd.state !== 'disc' || !e) {
    const open = cd.state === 'open';
    const bad = cd.state === 'unreadable';
    const loading = cd.state === 'loading' || (cd.state === 'disc' && !e);
    // An error is the one place a sentence earns its keep: what happened, and what to try (DESIGN.md §18).
    return (
      <div className="state">
        <div className="mark"><Icon name={bad ? 'alert' : 'disc'} cls={loading ? 'spin' : ''} /></div>
        {!bad ? <h2>{open ? 'トレイが開いています' : loading ? '読み込んでいます' : 'ディスクが入っていません'}</h2>
          : cd.reason === 'data' ? <><h2>音楽トラックがありません</h2><p>データ CD か DVD のようです。音楽 CD を入れてください。</p></>
            : <><h2>ディスクを読めませんでした</h2><p>傷や汚れ、またはドライブの不調かもしれません。取り出して、盤面を拭いてから入れ直してください。</p></>}
        {bad && cd.detail ? <span className="tag">{cd.detail}</span> : null}
        <div className="acts">
          {open ? <button className="btn outline" onClick={() => api('POST', '/cd/close').then(syncState)}><Icon name="up" />閉じる</button>
            : <button className="btn outline" onClick={() => api('POST', '/cd/eject').then(syncState)}><Icon name="eject" />開ける</button>}
        </div>
      </div>
    );
  }
  const m = cdMeta(e);
  const rels = cd.releases;
  const total = m.tracks.reduce((s, t) => s + t.duration, 0);
  const over = (k: string) => async (v: string) => editCd({ over: { ...S().cdEdit!.over, [k]: v } });
  const trackSet = (i: number, k: 'title' | 'artist') => async (v: string) => {
    const tracks = { ...S().cdEdit!.tracks, [i]: { ...S().cdEdit!.tracks[i], [k]: v } };
    editCd({ tracks });
  };
  const rel = (n: number) => editCd({ rel: (e.rel + n + rels!.length) % rels!.length, over: {}, tracks: {} });
  // The release picked decides what the fields start from: a key per release resets them.
  const k = `${cd.discid}-${e.rel}-${rels ? 'y' : 'n'}`;
  return (
    <div className="page cdpage">
      <div className="phead head" inert={!!job}>
        <div className="cover">
          {m.art_preview ? <img src={m.art_preview} alt="" /> : <div className="placeholder-art"><Icon name="disc" cls={rels == null ? 'spin' : ''} /></div>}
          <div className="ov"><button className="icon-btn" title="オンラインで探す" aria-label="オンラインで探す" onClick={() => openSheet({ type: 'cdart' })}><Icon name="globe" /></button></div>
        </div>
        <div className="fields">
          {rels && rels.length > 1 ? (
            <div className="rel">
              <button className="icon-btn" title="前の候補" aria-label="前の候補" onClick={() => rel(-1)}><Icon name="left" /></button>
              <span className="num">{e.rel + 1}/{rels.length}</span>
              <button className="icon-btn" title="次の候補" aria-label="次の候補" onClick={() => rel(1)}><Icon name="right" /></button>
              <span className="tag" style={{ marginLeft: 6 }}>{[rels[e.rel].country, rels[e.rel].discs > 1 ? `${rels[e.rel].disc}/${rels[e.rel].discs}` : ''].filter(Boolean).join(' ') || '—'}</span>
            </div>
          ) : null}
          {rels == null ? <div className="away"><Icon name="sync" cls="spin" />曲名を探しています</div> : null}
          <Ed key={`t${k}`} value={m.title} placeholder="タイトル" cls="h1" save={over('title')} />
          <Ed key={`a${k}`} value={m.artist} placeholder="アーティスト" cls="h2" save={over('artist')} />
          <div className="row-inline">
            <Ed key={`y${k}`} value={m.year} placeholder="年" cls="sm num" save={over('year')} style={{ width: '7ch' }} />
            <Ed key={`g${k}`} value={m.genre} placeholder="ジャンル" cls="sm" save={over('genre')} style={{ width: '16ch' }} />
          </div>
          <div className="facts"><span className="num">{m.tracks.length}</span><span className="sep">·</span>
            <span className="num">{mmss(total)}</span><span className="tag">FLAC 16/44.1</span></div>
        </div>
      </div>
      <div className="tracks" id="cdtracks" inert={!!job}>
        {m.tracks.map((t, i) => (
          <div key={`${k}-${i}`} className={`tr${job && job.track === i ? ' cur' : ''}${job && (job.track ?? -1) > i ? ' done' : ''}`}>
            <span />
            <span className="no num" style={{ padding: '2px 4px' }}>{String(i + 1).padStart(2, '0')}</span>
            <Ed value={t.title} placeholder={`Track ${i + 1}`} save={trackSet(i, 'title')} />
            <Ed value={t.artist} placeholder={m.artist || 'アーティスト'} cls="sm" save={trackSet(i, 'artist')} />
            <span className="dur num">{mmss(t.duration)}</span><span />
          </div>
        ))}
      </div>
      <div className="bottom">
        {job ? (
          <button className={`icon-btn lg${cd.eject_after ? ' on' : ''}`} aria-pressed={!!cd.eject_after}
            title={cd.eject_after ? '取り出しの予約を取り消す' : '終わったら取り出す'} aria-label="終わったら取り出す"
            onClick={() => api('POST', '/cd/eject_after', { on: !cd.eject_after }).then(syncState)}><Icon name="eject" /></button>
        ) : <button className="icon-btn lg" title="取り出す" aria-label="取り出す" onClick={() => api('POST', '/cd/eject').then(syncState)}><Icon name="eject" /></button>}
        <div style={{ flex: 1 }}>
          {job ? (
            <button className="btn block progress" style={vars({ '--p': `${job.progress * 100}%` })}>
              <Icon name="disc" cls="spin" /><span className="num">{job.detail || ''}</span>
              {cd.eject_after ? <span className="tag">終わったら取り出す</span> : null}
              <span className="aux num">{Math.round(job.progress * 100)}%</span>
            </button>
          ) : (
            <button className="btn primary block" onClick={async () => {
              (document.activeElement as HTMLElement | null)?.blur?.();
              await new Promise((r) => setTimeout(r, 30));
              const meta = cdMeta(S().cdEdit!);
              await api('POST', '/cd/rip', { meta: { ...meta, tracks: meta.tracks.map(({ title, artist }) => ({ title, artist })) } });
              syncState();
            }}><Icon name="toTray" /><span>トレイに送る</span><span className="aux num">{mmss(total)}</span></button>
          )}
        </div>
      </div>
    </div>
  );
}

/* Artwork search for the disc being ripped, in the sheet. */
export function CdArtSheet() {
  const e = useS((s) => s.cdEdit);
  if (!e) return null;
  const m = cdMeta(e);
  return <ArtSearch artist={m.artist} album={m.title} onBack={closeSheet}
    onPick={(url) => { editCd({ over: { ...S().cdEdit!.over, art_url: url } }); closeSheet(); }} />;
}
