import { memo } from 'react';
import { Icon } from '../icons';
import { fold } from '../lib/format';
import type { Album } from '../lib/types';
import { Cover } from '../components/ui';
import { devJobs, openAlbum, S, toggleSel, useCur, useS } from '../store';
import { pickFiles } from '../upload';

const Card = memo(function Card({ a, on }: { a: Album; on: boolean }) {
  return (
    <div className={`card${on ? ' sel' : ''}`} onClick={(e) => {
      if ((e.target as Element).closest('.pick')) return;
      // While something is selected, clicking keeps selecting (DESIGN.md §6).
      const s = S();
      if ((s.sel.size && s.selKind === 'album') || e.metaKey || e.ctrlKey || e.shiftKey) toggleSel(a.id);
      else openAlbum(a.id);
    }}>
      <div className="cv">
        <Cover art={a.art} />
        <button className="pick" aria-label="選択" aria-pressed={on} onClick={() => toggleSel(a.id)}><Icon name="check" /></button>
      </div>
      <div className="meta"><div className="t">{a.title || '—'}</div><div className="a">{a.display_artist || ''}</div></div>
    </div>
  );
});

export function AlbumGrid({ list }: { list: Album[] }) {
  const sel = useS((s) => (s.selKind === 'album' ? s.sel : null));
  return (
    <div className={`grid${sel?.size ? ' selecting' : ''}`}>
      {list.map((a) => <Card key={a.id} a={a} on={!!sel?.has(a.id)} />)}
    </div>
  );
}

/** What the search box leaves: the server's fuzzy matches, best first. */
export function useSearched<T extends { id: string }>(items: T[], kind: 'albums' | 'tracks', local: (x: T) => string): T[] {
  const q = useS((s) => s.q.trim());
  const hits = useS((s) => s.hits);
  if (!q) return items;
  if (!hits) return items.filter((x) => fold(local(x)).includes(fold(q)));   // until the first answer arrives
  const byId = new Map(items.map((x) => [x.id, x]));
  return hits[kind].map((id) => byId.get(id)).filter(Boolean) as T[];
}

export function AlbumsView() {
  const d = useCur()!;
  const albums = useS((s) => s.albums);
  const scanning = useS((s) => devJobs(d.id!, s).some((j) => j.kind === 'scan'));
  const list = useSearched(albums, 'albums', (a) => `${a.title} ${a.display_artist} ${a.year} ${a.genre}`);
  if (!albums.length) {
    return (
      <div className="grid">
        <button className="empty" style={{ gridColumn: '1 / -1' }} onClick={() => (scanning ? null : pickFiles())}>
          <Icon name={scanning ? 'sync' : 'upload'} cls={scanning ? 'spin' : ''} /><span>{scanning ? '読み込み中' : 'ファイルやフォルダをドロップ'}</span>
        </button>
      </div>
    );
  }
  if (!list.length) return <div className="grid"><div className="sub" style={{ gridColumn: '1 / -1', padding: '16px 0' }}>一致するアルバムはありません</div></div>;
  return <AlbumGrid list={list} />;
}
