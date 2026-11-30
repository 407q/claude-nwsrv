import { useEffect, useState } from 'react';
import { Icon } from '../icons';
import type { ArtResult } from '../lib/types';
import { TipBtn } from '../components/ui';
import { api, useS } from '../store';

/* Cover search across MusicBrainz / Cover Art Archive and iTunes. */
export function ArtSearch({ artist, album, onPick, onBack }: { artist: string; album: string; onPick: (url: string) => void; onBack: () => void }) {
  const [qa, setQa] = useState(artist || '');
  const [qb, setQb] = useState(album || '');
  const [res, setRes] = useState<ArtResult[] | null>(null);
  const [broken, setBroken] = useState<Set<string>>(new Set());
  const online = useS((s) => s.settings?.online);
  const run = async (a = qa, b = qb) => {
    setRes(null);
    setRes(await api<ArtResult[]>('GET', `/art/search?artist=${encodeURIComponent(a)}&album=${encodeURIComponent(b)}`));
  };
  useEffect(() => { run(artist, album); }, [artist, album]);
  const key = (e: React.KeyboardEvent) => { if (e.key === 'Enter') run(); };
  return (
    <div className="artsearch">
      <TipBtn icon="left" title="戻る" onClick={onBack} />
      <div className="q">
        <label className="search"><Icon name="search" /><input type="search" value={qa} placeholder="アーティスト" onChange={(e) => setQa(e.target.value)} onKeyDown={key} /></label>
        <label className="search"><Icon name="search" /><input type="search" value={qb} placeholder="タイトル" onChange={(e) => setQb(e.target.value)} onKeyDown={key} /></label>
      </div>
      <div className="artgrid">
        {res == null ? Array.from({ length: 6 }, (_, i) => <div key={i}><div className="cv pulse" /></div>)
          : !res.length ? <div className="sub" style={{ gridColumn: '1/-1' }}>{online === false ? 'オンライン検索はオフです' : '—'}</div>
            : res.filter((r) => !broken.has(r.thumb)).map((r) => (
              <button key={r.thumb} onClick={() => onPick(r.full)}>
                <div className="cv">
                  <img src={r.thumb} alt="" loading="lazy" onError={() => setBroken((b) => new Set(b).add(r.thumb))} />
                  <span className="src"><span className="tag">{r.source === 'caa' ? 'MB' : 'iT'}</span></span>
                </div>
                <div className="t">{r.title}</div><div className="a">{[r.artist, r.year].filter(Boolean).join(' · ')}</div>
              </button>
            ))}
      </div>
    </div>
  );
}
