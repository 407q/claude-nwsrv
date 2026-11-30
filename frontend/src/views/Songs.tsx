import { useMemo } from 'react';
import { Icon } from '../icons';
import { fmtTag, mmss, num } from '../lib/format';
import type { Track } from '../lib/types';
import { Cover } from '../components/ui';
import { openAlbum, set, toggleSel, useS } from '../store';
import { useSearched } from './Albums';

const MAX = 2000;

function val(t: Track, key: string): string | number {
  return key === 'title' ? t.title : key === 'album' ? t.album || '' : key === 'duration' ? t.duration
    : key === 'format' ? t.codec : (t.artist || t.albumartist || '');
}

export function SongsView() {
  const tracks = useS((s) => s.tracks);
  const { key, dir } = useS((s) => s.sort);
  const sel = useS((s) => (s.selKind === 'track' ? s.sel : null));
  const found = useSearched(tracks, 'tracks', (t) => `${t.title} ${t.artist} ${t.albumartist} ${t.album} ${t.genre}`);
  // "rel": as the search ranked them. Any header click sorts by that column instead.
  const list = useMemo(() => key === 'rel' ? found : found.slice().sort((a, b) => {
    const x = val(a, key), y = val(b, key);
    const c = typeof x === 'number' ? x - (y as number) : String(x).localeCompare(String(y), 'ja');
    return c * dir || (a.album || '').localeCompare(b.album || '', 'ja') || a.disc - b.disc || a.track - b.track;
  }), [found, key, dir]);
  const selecting = !!sel?.size;
  const Head = ({ k, label, cls = '' }: { k: string; label: string; cls?: string }) => (
    <span className={cls}>
      <button aria-sort={key === k ? (dir > 0 ? 'ascending' : 'descending') : undefined}
        onClick={() => set({ sort: { key: k, dir: key === k ? -dir : 1 } })}>
        {label}{key === k ? <Icon name={dir > 0 ? 'sortUp' : 'sortDown'} /> : null}
      </button>
    </span>
  );
  const shown = list.slice(0, MAX);
  return (
    <div className={`songs${selecting ? ' selecting' : ''}`}>
      <div className="sr head"><span /><span />
        <Head k="title" label="タイトル" /><Head k="artist" label="アーティスト" cls="s" /><Head k="album" label="アルバム" cls="s" />
        <Head k="format" label="形式" cls="s" /><Head k="duration" label="時間" cls="dur" />
      </div>
      {shown.map((t) => {
        const on = !!sel?.has(t.id);
        return (
          <div key={t.id} className={`sr${on ? ' sel' : ''}`} onClick={(e) => {
            if ((e.target as Element).closest('.t')) { openAlbum(t.album_id, t.id); return; }
            toggleSel(t.id, 'track');
          }}>
            <span className="ck"><Icon name="check" /></span>
            <div className="th"><Cover art={t.art || t.album_art} /></div>
            <div className="t">{t.title}</div>
            <div className="s">{t.artist || t.albumartist}</div>
            <div className="s">{t.album}</div>
            <span className="tag">{fmtTag(t)}</span>
            <span className="dur num">{mmss(t.duration)}</span>
          </div>
        );
      })}
      {!list.length && tracks.length ? <div className="sub" style={{ padding: '24px 0' }}>一致する曲はありません</div> : null}
      {list.length > shown.length ? <div className="sub" style={{ padding: '16px 0' }}>他 {num(list.length - shown.length)} 曲 · 検索で絞り込めます</div> : null}
    </div>
  );
}
