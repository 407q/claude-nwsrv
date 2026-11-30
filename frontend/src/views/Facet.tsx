/* Artists and genres: a list on the left, that entry's albums on the right. */
import { useMemo } from 'react';
import { fold, num } from '../lib/format';
import type { Album } from '../lib/types';
import { set, S, useS } from '../store';
import { AlbumGrid } from './Albums';

export interface Group { name: string; own: Album[]; guest: Album[] }

const NONE = '—';

/** Albums by artist. An album counts as the artist's own under its album artist
    (or Various Artists), and as an appearance under everyone else who performs on
    it, so a compilation or a guest spot is found under that person too. */
export function artistGroups(albums: Album[]): Map<string, Group> {
  const m = new Map<string, Group>();
  const add = (name: string, a: Album, own: boolean) => {
    const k = fold(name) || NONE;
    let g = m.get(k);
    if (!g) m.set(k, (g = { name: name || NONE, own: [], guest: [] }));
    const list = own ? g.own : g.guest;
    if (list[list.length - 1] === a) return;
    // Their own album names them as they would be named: prefer that spelling.
    if (own && !g.own.length) g.name = name || NONE;
    list.push(a);
  };
  for (const a of albums) {
    add(a.display_artist, a, true);
    for (const p of a.artists || []) if (fold(p) !== fold(a.display_artist)) add(p, a, false);
  }
  return m;
}

function genreGroups(albums: Album[]): Map<string, Group> {
  const m = new Map<string, Group>();
  for (const a of albums) {
    const k = fold(a.genre) || NONE;
    if (!m.has(k)) m.set(k, { name: a.genre || NONE, own: [], guest: [] });
    m.get(k)!.own.push(a);
  }
  return m;
}

export function Facet({ kind }: { kind: 'artists' | 'genres' }) {
  const albums = useS((s) => s.albums);
  const q = fold(useS((s) => s.q));
  const selected = useS((s) => s.facet[kind]);
  const groups = useMemo(() => (kind === 'artists' ? artistGroups(albums) : genreGroups(albums)), [albums, kind]);
  const keys = [...groups.keys()]
    .filter((k) => { const g = groups.get(k)!; return !q || fold(`${g.name} ${[...g.own, ...g.guest].map((a) => a.title).join(' ')}`).includes(q); })
    .sort((x, y) => Number(x === NONE) - Number(y === NONE) || groups.get(x)!.name.localeCompare(groups.get(y)!.name, 'ja'));
  const sel = selected && keys.includes(selected) ? selected : keys[0] || null;
  const g = sel ? groups.get(sel)! : null;
  const label = (n: string) => (n === NONE ? (kind === 'genres' ? 'ジャンルなし' : NONE) : n);
  const tracks = g ? g.own.reduce((s, a) => s + a.track_count, 0) : 0;
  return (
    <div className="facet">
      <div className="list">{keys.map((k) => {
        const x = groups.get(k)!;
        return (
          <button key={k} className="item" aria-current={k === sel ? 'true' : 'false'}
            onClick={() => set({ facet: { ...S().facet, [kind]: k } })}>
            <span className="name">{label(x.name)}</span><span className="count num">{x.own.length + x.guest.length}</span>
          </button>
        );
      })}</div>
      <div>
        {g ? (
          <div className="fh">
            <h3>{label(g.name)}</h3>
            <div className="facts">
              {g.own.length ? <><span className="num">{g.own.length} アルバム</span><span className="sep">·</span><span className="num">{num(tracks)} 曲</span></> : null}
              {g.own.length && g.guest.length ? <span className="sep">·</span> : null}
              {g.guest.length ? <span className="num">参加 {g.guest.length}</span> : null}
            </div>
          </div>
        ) : null}
        {g?.own.length ? <AlbumGrid list={g.own} /> : null}
        {g?.guest.length ? <>
          {/* Same grid, its own heading: the albums someone appears on, apart from their own. */}
          <div className="fh sub-h"><h4>参加作品</h4></div>
          <AlbumGrid list={g.guest} />
        </> : null}
      </div>
    </div>
  );
}
