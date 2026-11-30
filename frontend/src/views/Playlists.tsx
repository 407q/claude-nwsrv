import { useRef, useState } from 'react';
import { Icon } from '../icons';
import { fold, mmss } from '../lib/format';
import type { Playlist } from '../lib/types';
import { newPlaylist, transferMenu } from '../components/menus';
import { Arm, Cover, Ed, Mosaic } from '../components/ui';
import { api, openAlbum, set, setView, syncState, useLive, useS } from '../store';

export function PlaylistsView() {
  const playlists = useS((s) => s.playlists);
  const live = useLive();
  return (
    <div className="pgrid">
      {live ? (
        <button className="pcard new" onClick={(e) => newPlaylist(e.currentTarget)}>
          <div className="mosaic one"><Icon name="plus" /></div><div className="t">新しいプレイリスト</div><div className="a"> </div>
        </button>
      ) : null}
      {playlists.map((p) => (
        <button key={p.id} className="pcard" onClick={() => setView(`pl:${p.id}`)}>
          <Mosaic keys={p.arts || []} /><div className="t">{p.name}</div>
          <div className="a"><span className="num">{p.count} 曲 · {mmss(p.duration)}</span>
            {p.missing ? <span style={{ color: 'var(--warn)' }}> · ! {p.missing}</span> : null}</div>
        </button>
      ))}
    </div>
  );
}

export function PlaylistView() {
  const p = useS((s) => s.pl);
  const live = useLive();
  const q = fold(useS((s) => s.q));
  const dragFrom = useRef<number | null>(null);
  const [over, setOver] = useState<{ idx: number; top: boolean } | null>(null);
  const [dragging, setDragging] = useState<number | null>(null);
  if (!p) return null;
  const items = p.items;
  const dur = items.reduce((s, i) => s + (i.duration || 0), 0);
  const missing = items.filter((i) => !i.track_id).length;
  const ro = !live;
  const order = () => items.map((i) => i.pos);
  const save = async (seq: number[]) => { set({ pl: await api<Playlist>('PATCH', `/playlists/${p.id}`, { order: seq }) }); syncState(); };
  const drop = (idx: number, top: boolean) => {
    const from = dragFrom.current;
    dragFrom.current = null; setOver(null);
    if (from == null) return;
    const seq = order(); const [m] = seq.splice(from, 1);
    let to = idx + (top ? 0 : 1); if (from < to) to--;
    seq.splice(to, 0, m);
    save(seq);
  };
  return (
    <div className={`page pl-page${ro ? ' readonly' : ''}`}>
      <button className="back" onClick={() => setView('playlists')}><Icon name="left" />プレイリスト</button>
      <div className="phead">
        <Mosaic keys={items.map((i) => i.album_art)} />
        <div className="fields">
          <Ed value={p.name} placeholder="プレイリスト" cls="h1" save={async (v) => { set({ pl: await api('PATCH', `/playlists/${p.id}`, { name: v }) }); syncState(); }} />
          <div className="facts">
            <span className="num">{items.length}</span><span className="sep">·</span><span className="num">{mmss(dur)}</span>
            {missing ? <span className="tag" style={{ color: 'var(--warn)' }} title="見つからない曲">! {missing}</span> : null}
            <span className="tag">{p.path}</span>
          </div>
        </div>
        <div className="acts">
          <button className="btn outline" disabled={ro || !items.length} onClick={(e) => transferMenu(e.currentTarget, { playlists: [p.id] })}><Icon name="send" />転送</button>
          {ro ? null : <Arm className="icon-btn lg danger" title="プレイリストを削除" icon="trash"
            onCommit={async () => { await api('DELETE', `/playlists/${p.id}`); setView('playlists'); }} />}
        </div>
      </div>
      {items.length ? (
        <div className="ptable">
          <div className="pr thead"><span /><span className="pos">#</span><span /><span>タイトル</span>
            <span className="s artist">アーティスト</span><span className="s album">アルバム</span><span /><span /></div>
          {items.map((it, idx) => {
            if (q && !fold(`${it.title} ${it.artist} ${it.album} ${it.albumartist} ${it.raw}`).includes(q)) return null;
            const cls = ['pr', it.track_id ? '' : 'missing', dragging === idx ? 'dragging' : '',
              over?.idx === idx ? (over.top ? 'over-top' : 'over-bot') : ''].filter(Boolean).join(' ');
            return (
              <div key={`${it.pos}-${idx}`} className={cls} draggable={!ro}
                onDragStart={ro ? undefined : (e) => { dragFrom.current = idx; setDragging(idx); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', ''); }}
                onDragEnd={() => { setDragging(null); setOver(null); }}
                onDragOver={ro ? undefined : (e) => {
                  if (dragFrom.current == null) return;
                  e.preventDefault();
                  const r = e.currentTarget.getBoundingClientRect();
                  const top = e.clientY < r.top + r.height / 2;
                  if (over?.idx !== idx || over.top !== top) setOver({ idx, top });
                }}
                onDragLeave={() => setOver((o) => (o?.idx === idx ? null : o))}
                onDrop={ro ? undefined : (e) => { e.preventDefault(); drop(idx, over?.idx === idx ? over.top : true); }}>
                <span className="grip">{ro ? null : <Icon name="grip" />}</span>
                <span className="pos num">{idx + 1}</span>
                <div className="th">{it.track_id ? <Cover art={it.art || it.album_art} /> : <Icon name="alert" />}</div>
                <div className="t" title={it.track_id ? '' : '見つかりません'}>{it.track_id ? it.title : it.raw}</div>
                <div className="s artist">{it.track_id ? (it.artist || it.albumartist) : ''}</div>
                <div className="s album link" onClick={() => it.album_id && openAlbum(it.album_id)}>{it.album || ''}</div>
                <span className="dur num">{it.track_id ? mmss(it.duration) : ''}</span>
                {ro ? <span /> : <Arm className="icon-btn danger rm" title="外す" icon="x" onCommit={() => save(order().filter((x) => x !== it.pos))} />}
              </div>
            );
          })}
        </div>
      ) : (
        <div className="state" style={{ minHeight: '40vh' }}>
          <div className="mark"><Icon name="listPlus" /></div>
          <div className="acts">
            <button className="btn outline" onClick={() => setView('albums')}><Icon name="library" />アルバム</button>
            <button className="btn outline" onClick={() => setView('songs')}><Icon name="note" />曲</button>
          </div>
        </div>
      )}
    </div>
  );
}
