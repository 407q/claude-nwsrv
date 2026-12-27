/* One editor, two back ends (DESIGN.md §11): the same look whether the album is on a DAP or waiting in the tray. */
import { useEffect, useState, type ReactNode } from 'react';
import { Icon } from '../icons';
import { decibel, artSrc, fmtLabel, fmtTag, gb, mmss } from '../lib/format';
import type { AlbumDetail, Track } from '../lib/types';
import { formatMenu, playlistMenu, transferMenu } from '../components/menus';
import { Arm, Cover, Dot, Ed, TipBtn } from '../components/ui';
import { api, closeSheet, cur, S, set, setView, syncState, toast, useCur, useLive, useS, type Sheet } from '../store';
import { FmtChip, trayFormat, WriteBtn } from '../views/Pages';
import { dropImage, pickArt } from '../upload';
import { ArtSearch } from './ArtSearch';

type AlbumSheetT = Extract<Sheet, { type: 'album' }>;

const SRC = {
  device: {
    patch: (id: string, b: object) => api<AlbumDetail>('PATCH', `/albums/${id}`, b),
    patchTrack: (tid: string, b: object) => api('PATCH', `/tracks/${tid}`, b).then((r) => r.album as AlbumDetail),
    delTrack: (tid: string) => api('DELETE', `/tracks/${tid}`),
    art: (id: string, fd: FormData) => api<AlbumDetail>('PUT', `/albums/${id}/art`, fd),
    delArt: (id: string) => api<AlbumDetail>('DELETE', `/albums/${id}/art`),
    trackArt: (tid: string, fd: FormData) => api('PUT', `/tracks/${tid}/art`, fd).then((r) => r.album as AlbumDetail),
    delTrackArt: (tid: string) => api('DELETE', `/tracks/${tid}/art`).then((r) => r.album as AlbumDetail),
    del: (id: string) => api('DELETE', `/albums/${id}`),
  },
  tray: {
    patch: (id: string, b: object) => api<AlbumDetail>('PATCH', `/tray/${id}`, b),
    patchTrack: (tid: string, b: object) => api<AlbumDetail>('PATCH', `/tray/tracks/${tid}`, b),
    delTrack: (tid: string) => api('DELETE', `/tray/tracks/${tid}`),
    art: (id: string, fd: FormData) => api<AlbumDetail>('PUT', `/tray/${id}/art`, fd),
    delArt: (id: string) => api<AlbumDetail>('DELETE', `/tray/${id}/art`),
    trackArt: (tid: string, fd: FormData) => api<AlbumDetail>('PUT', `/tray/tracks/${tid}/art`, fd),
    delTrackArt: (tid: string) => api<AlbumDetail>('DELETE', `/tray/tracks/${tid}/art`),
    del: (id: string) => api('DELETE', `/tray/${id}`),
  },
};

const setSub = (sub: AlbumSheetT['sub']) => { const sh = S().sheet as AlbumSheetT; set({ sheet: { ...sh, sub } }); };
const setAlbum = (album: AlbumDetail) => { set({ album }); const sh = S().sheet; if (sh?.type === 'album') set({ sheet: { ...sh, id: album.id } }); };

export async function setAlbumArt(file: File) {
  const sh = S().sheet as AlbumSheetT;
  const fd = new FormData(); fd.append('file', file);
  setAlbum(await SRC[sh.src].art(S().album!.id, fd)); syncState();
}
async function setTrackArt(tid: string, file: File) {
  const sh = S().sheet as AlbumSheetT;
  const fd = new FormData(); fd.append('file', file);
  setAlbum(await SRC[sh.src].trackArt(tid, fd)); syncState();
}

/** Footer row shared by the album and track views. */
export function SheetBody({ children, foot }: { children: ReactNode; foot?: ReactNode }) {
  return <>
    <TipBtn icon="x" title="閉じる" onClick={closeSheet} cls="icon-btn lg close" />
    <div className="body">{children}</div>
    {foot ? <div className="foot">{foot}</div> : null}
  </>;
}

function DropCover({ children, onFile, enabled }: { children: ReactNode; onFile: (f: File) => void; enabled: boolean }) {
  return <div className="cover" ref={(el) => (el && enabled ? dropImage(el, onFile) : undefined)}>{children}</div>;
}

export function AlbumSheet({ sh }: { sh: AlbumSheetT }) {
  const a = useS((s) => s.album);
  const live = useLive();
  if (!a) return null;
  if (sh.sub === 'art') {
    return <SheetBody><ArtSearch artist={a.display_artist || a.albumartist} album={a.title} onBack={() => setSub(null)}
      onPick={async (url) => { const fd = new FormData(); fd.append('url', url); setAlbum(await SRC[sh.src].art(a.id, fd)); setSub(null); syncState(); }} /></SheetBody>;
  }
  if (sh.sub && typeof sh.sub === 'object') return <TrackSheet sh={sh} a={a} tid={sh.sub.track} />;
  const isTray = sh.src === 'tray';
  const src = SRC[sh.src];
  const ro = !isTray && !live;
  const save = (k: string) => async (v: string) => { setAlbum(await src.patch(a.id, { [k]: v })); syncState(); };
  const dur = a.tracks.reduce((s, t) => s + t.duration, 0);
  const fmts = [...new Set(a.tracks.map(fmtTag))];
  return (
    <SheetBody foot={<>
      {ro ? null : <Arm title={isTray ? 'トレイから捨てる' : 'デバイスから削除'} icon="trash"
        onCommit={async () => { await src.del(a.id); closeSheet(); syncState(); }} />}
      <div className="spacer" />
      {ro ? <span className="away"><Dot d={cur()} />閲覧のみ</span> : null}
    </>}>
      <div className={ro ? 'readonly' : ''}>
        <div className="head">
          <DropCover enabled={!ro} onFile={setAlbumArt}>
            <Cover art={a.art} kind="cover" />
            {ro ? null : (
              <div className="ov">
                <TipBtn icon="upload" title="画像を選ぶ" onClick={() => pickArt(setAlbumArt)} />
                <TipBtn icon="globe" title="オンラインで探す" onClick={() => setSub('art')} />
                {a.art ? <TipBtn icon="trash" title="画像を外す" onClick={async () => { setAlbum(await src.delArt(a.id)); syncState(); }} /> : null}
              </div>
            )}
          </DropCover>
          <div className="fields">
            <Ed value={a.title} placeholder="タイトル" cls="h1" save={save('title')} />
            {/* Empty album artist: the computed label shows as the placeholder (DESIGN.md §9). */}
            <Ed value={a.albumartist} placeholder={a.display_artist || 'アーティスト'} cls="h2" save={save('albumartist')} />
            <div className="row-inline">
              <Ed value={a.year} placeholder="年" cls="sm num" save={save('year')} style={{ width: '7ch' }} inputMode="numeric" />
              <Ed value={a.genre} placeholder="ジャンル" cls="sm" save={save('genre')} style={{ width: '16ch' }} />
            </div>
            <div className="facts">
              <span className="num">{a.tracks.length}</span><span className="sep">·</span><span className="num">{mmss(dur)}</span>
              {fmts.slice(0, 3).map((f) => <span key={f} className="tag">{f}</span>)}
            </div>
          </div>
        </div>
        {isTray ? (
          <div className="album-acts">
            <WriteBtn a={a} after={closeSheet} />
            <FmtChip a={a} onPick={async (v) => { setAlbum(await src.patch(a.id, { format: v })); syncState(); }} />
          </div>
        ) : (
          <div className="album-acts">
            <button className="btn outline" disabled={ro} onClick={(e) => transferMenu(e.currentTarget, { albums: [a.id] })}><Icon name="send" />転送</button>
            <button className="btn outline" disabled={ro} onClick={(e) => playlistMenu(e.currentTarget, { album_ids: [a.id] })}><Icon name="listPlus" />プレイリスト</button>
            <button className="btn outline" disabled={ro} onClick={(e) => formatMenu(e.currentTarget, '', async (spec) => {
              await api('POST', `/albums/${a.id}/convert`, { format: spec }); toast(fmtLabel(spec)); syncState();
            }, { keep: false, can: cur()?.playable })}><Icon name="wave" />形式</button>
          </div>
        )}
        <div className="tracks" id="tracks"><TrackRows a={a} ro={ro} isTray={isTray} /></div>
      </div>
    </SheetBody>
  );
}

function parseNo(v: string) {
  const m = String(v).trim().match(/^(?:(\d+)\s*[-.:]\s*)?(\d+)$/);
  return m ? (m[1] ? { disc: +m[1], track: +m[2] } : { track: +m[2] }) : null;
}

function TrackRows({ a, ro, isTray }: { a: AlbumDetail; ro: boolean; isTray: boolean }) {
  const src = SRC[isTray ? 'tray' : 'device'];
  const multi = Math.max(...a.tracks.map((t) => t.disc), 1) > 1;
  const rows: ReactNode[] = [];
  let disc: number | null = null;
  for (const t of a.tracks) {
    if (multi && t.disc !== disc) { disc = t.disc; rows.push(<div key={`d${disc}`} className="disc num">Disc {disc}</div>); }
    const no = multi ? `${t.disc}-${String(t.track).padStart(2, '0')}` : String(t.track).padStart(2, '0');
    const saveT = (k: string) => async (v: string) => {
      const body = k === 'no' ? parseNo(v) : { [k]: v };
      if (!body) throw new Error('bad');
      setAlbum(await src.patchTrack(t.id, body)); syncState();
    };
    // Own artwork shows; inherited artwork is simply absent (the album cover already says it).
    const own = !!t.art && t.art !== a.art;
    rows.push(
      <div key={t.id} className="tr" data-id={t.id}>
        <div className={`ta${own ? '' : ' inherit'}`} title="曲の画像" ref={(el) => (el && !ro ? dropImage(el, (f) => setTrackArt(t.id, f)) : undefined)}>
          {own ? <img src={artSrc(t.art)} alt="" /> : null}
          {ro ? null : (
            <button className="x" aria-label={own ? '曲の画像を外す' : '曲の画像を選ぶ'}
              onClick={async () => { if (own) setAlbum(await src.delTrackArt(t.id)); else pickArt((f) => setTrackArt(t.id, f)); }}>
              <Icon name={own ? 'x' : 'upload'} />
            </button>
          )}
        </div>
        <Ed value={no} placeholder="#" cls="no num" save={saveT('no')} inputMode="numeric" />
        <Ed value={t.title} placeholder="タイトル" save={saveT('title')} />
        <Ed value={t.artist} placeholder={a.albumartist || a.display_artist || 'アーティスト'} cls="sm" save={saveT('artist')} />
        <span className="dur num" title={fmtTag(t)}>{mmss(t.duration)}</span>
        <span className="acts">
          {isTray && t.format ? <span className="fmt set" style={{ marginRight: 4 }}>{fmtLabel(t.format)}</span> : null}
          {!isTray && !ro ? <TipBtn icon="listPlus" title="プレイリストに追加" onClick={(e) => playlistMenu(e.currentTarget, { track_ids: [t.id] })} /> : null}
          <TipBtn icon="right" title="詳細" onClick={() => setSub({ track: t.id })} />
          {ro ? null : <Arm className="icon-btn danger del" title="曲を削除" icon="trash" onCommit={async () => {
            const r = await src.delTrack(t.id);
            if (r.deleted || !r.tracks) { closeSheet(); syncState(); return; }
            setAlbum(r); syncState();
          }} />}
        </span>
      </div>,
    );
  }
  return <>{rows}</>;
}

/* ---------------------------------------------------------------- track detail */
function TrackSheet({ sh, a, tid }: { sh: AlbumSheetT; a: AlbumDetail; tid: string }) {
  const isTray = sh.src === 'tray';
  const src = SRC[sh.src];
  const live = useLive();
  useCur();
  const ro = !isTray && !live;
  const i = a.tracks.findIndex((t) => t.id === tid);
  const [detail, setDetail] = useState<Track | null>(null);
  useEffect(() => {
    if (isTray || i < 0) return;
    let alive = true;
    api<Track>('GET', `/tracks/${tid}`).then((t) => alive && setDetail(t));
    return () => { alive = false; };
  }, [tid, a, isTray, i]);
  useEffect(() => { if (i < 0) setSub(null); }, [i]);
  if (i < 0) return null;
  const t: Track | null = isTray ? { ...a.tracks[i], album: a.title, albumartist: a.albumartist, album_art: a.art } : detail?.id === tid ? detail : null;
  if (!t) return <SheetBody><div /></SheetBody>;
  const go = (j: number) => setSub({ track: a.tracks[j].id });
  const save = (k: string) => async (v: string) => {
    const body = k === 'disc' || k === 'track' ? { [k]: +v || 0 } : { [k]: v };
    const r = await src.patchTrack(tid, body);
    setAlbum(r);
    if (!isTray && !r.tracks.some((x) => x.id === tid)) {
      // The track moved to another album: follow it there.
      const nt = await api<Track>('GET', `/tracks/${tid}`);
      setAlbum(await api<AlbumDetail>('GET', `/albums/${nt.album_id}`));
    }
    syncState();
  };
  const own = !!t.art && t.art !== t.album_art;
  const art = own ? t.art : t.album_art;
  const kv = (k: string, v: ReactNode) => <><div className="k">{k}</div><div className="v">{v}</div></>;
  const fixed = (v: ReactNode) => <div className="ed" style={{ pointerEvents: 'none' }}>{v}</div>;
  const fileInfo = [fmtTag(t), t.channels ? `${t.channels}ch` : '', t.bitrate ? `${Math.round(t.bitrate / 1000)} kbps` : '', t.size ? gb(t.size) : ''].filter(Boolean).join(' · ');
  const fmtCtl = isTray
    ? <button className={`fmt${t.format ? ' set' : ''}`} style={{ marginLeft: 8 }} onClick={(e) => formatMenu(e.currentTarget, t.format || 'auto', async (v) => {
      setAlbum(await src.patchTrack(tid, { format: v === 'auto' ? '' : v }));
    }, { auto: `アルバムに従う（${trayFormat(a)}）`, can: cur()?.playable })}>{t.format ? fmtLabel(t.format) : <span className="from">アルバムに従う</span>}<Icon name="updown" /></button>
    : ro ? null : <button className="fmt" style={{ marginLeft: 8 }} onClick={(e) => formatMenu(e.currentTarget, '', async (spec) => {
      await api('POST', `/tracks/${tid}/convert`, { format: spec }); toast(fmtLabel(spec)); syncState();
    }, { keep: false, can: cur()?.playable })}>変える<Icon name="updown" /></button>;
  return (
    <SheetBody foot={ro ? null : <>
      <Arm title="曲を削除" icon="trash" onCommit={async () => {
        const r = await src.delTrack(tid);
        if (r.deleted || !r.tracks) { closeSheet(); syncState(); return; }
        setAlbum(r); setSub(null); syncState();
      }} />
      <div className="spacer" />
      {isTray ? null : <button className="btn outline" onClick={(e) => playlistMenu(e.currentTarget, { track_ids: [tid] })}><Icon name="listPlus" />プレイリスト</button>}
    </>}>
      <div className={ro ? 'readonly' : ''}>
        <div className="td-nav">
          <TipBtn icon="left" title="アルバムへ戻る" onClick={() => setSub(null)} />
          <span className="spacer" />
          <TipBtn icon="up" title="前の曲" onClick={() => go(i - 1)} disabled={i === 0} />
          <span className="num">{i + 1}/{a.tracks.length}</span>
          <TipBtn icon="up" title="次の曲" onClick={() => go(i + 1)} disabled={i === a.tracks.length - 1} style={{ transform: 'rotate(180deg)' }} />
          <span style={{ width: 40 }} />
        </div>
        <div className="head td-head">
          <DropCover enabled={!ro} onFile={(f) => setTrackArt(tid, f)}>
            <Cover art={art} kind="cover" />
            {ro ? null : (
              <div className="ov">
                <TipBtn icon="upload" title="曲の画像を選ぶ" onClick={() => pickArt((f) => setTrackArt(tid, f))} />
                {own ? <TipBtn icon="x" title="アルバムの画像に戻す" onClick={async () => setAlbum(await src.delTrackArt(tid))} /> : null}
              </div>
            )}
          </DropCover>
          <div className="fields">
            <Ed value={t.title} placeholder="タイトル" cls="h1" save={save('title')} />
            <Ed value={t.artist} placeholder={t.albumartist || a.display_artist || 'アーティスト'} cls="h2" save={save('artist')} />
          </div>
        </div>
        <div className="kv">
          {kv('アルバム', isTray ? fixed(t.album) : <Ed value={t.album} placeholder="アルバム" save={save('album')} />)}
          {kv('アルバムアーティスト', isTray ? fixed(t.albumartist || a.display_artist)
            : <Ed value={t.albumartist} placeholder={a.display_artist || 'アルバムアーティスト'} save={save('albumartist')} />)}
          {kv('作曲者', <Ed value={t.composer} placeholder="—" save={save('composer')} />)}
          {kv('ディスク', <Ed value={String(t.disc)} placeholder="1" cls="num" save={save('disc')} inputMode="numeric" style={{ width: '8ch' }} />)}
          {kv('トラック', <Ed value={String(t.track)} placeholder="#" cls="num" save={save('track')} inputMode="numeric" style={{ width: '8ch' }} />)}
          <div className="k" style={{ marginTop: 20 }}>形式</div>
          <div className="v" style={{ marginTop: 20, display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 4 }}><span className="stat">{fileInfo}</span>{fmtCtl}</div>
          {t.gain != null ? kv('音量', <div className="v stat" title="ReplayGain">{decibel(t.gain)}{t.album_gain != null ? <span className="faint"> · アルバム {decibel(t.album_gain)}</span> : null}</div>) : null}
          {kv('ファイル', <div className="v mono">{isTray ? t.name : t.path}</div>)}
          {!isTray && t.playlists?.length ? kv('プレイリスト', <div className="chips">{t.playlists.map((p) => (
            <button key={p.id} className="chip" onClick={() => { closeSheet(); setView(`pl:${p.id}`); }}><Icon name="list" />{p.name}</button>
          ))}</div>) : null}
        </div>
      </div>
    </SheetBody>
  );
}
