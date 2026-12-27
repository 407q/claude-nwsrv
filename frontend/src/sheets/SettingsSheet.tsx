import { Fragment, useRef, useState } from 'react';
import { Icon } from '../icons';
import { gb, num, vars, when } from '../lib/format';
import type { Backup, Settings } from '../lib/types';
import { Arm, Dot, Gh, Line, Seg, Switch, TipBtn } from '../components/ui';
import { PopNote, PopRow } from '../components/menus';
import { api, applyTheme, connected, popover, set, syncState, toast, useS } from '../store';
import { SheetBody } from './AlbumSheet';

async function setSetting<K extends keyof Settings>(k: K, v: Settings[K]) {
  set({ settings: await api<Settings>('PATCH', '/settings', { [k]: v }) });
  if (k === 'theme') applyTheme(v as string);
  if (k === 'compilation_label') { set({ rev: -1 }); syncState(); }
}

export function SettingsSheet() {
  const s = useS((st) => st.settings);
  if (!s) return null;
  return (
    <SheetBody>
      <div className="settings">
        <div className="grp"><div className="ed h1" style={{ pointerEvents: 'none' }}>設定</div></div>
        <div className="grp"><Gh>表示</Gh>
          <Line label="テーマ">
            <Seg options={[['auto', <Icon name="auto" />, 'システムに合わせる'], ['light', <Icon name="sun" />, 'ライト'], ['dark', <Icon name="moon" />, 'ダーク']]}
              value={s.theme} onPick={(v) => setSetting('theme', v)} />
          </Line>
          <Line label="アルバムアーティストがないアルバム">
            <Seg options={[['various', 'Various Artists'], ['names', 'A、B、他N名']]} value={s.compilation_label} onPick={(v) => setSetting('compilation_label', v)} />
          </Line>
        </div>
        <div className="grp"><Gh>オンライン</Gh>
          <Line label="曲名とジャケットをオンラインで探す" hint="MusicBrainz · Cover Art Archive · iTunes"><Switch on={s.online} onChange={(v) => setSetting('online', v)} /></Line>
          <div style={{ marginTop: 10 }}>
            <div style={{ fontSize: 13, color: 'var(--fg-muted)', marginBottom: 6 }}>MusicBrainz に伝える連絡先</div>
            <input className="field" defaultValue={s.mb_contact} placeholder="mail@example.com" spellCheck={false} onBlur={(e) => e.target.value !== s.mb_contact && setSetting('mb_contact', e.target.value)} />
          </div>
        </div>
        <div className="grp"><Gh>トレイ</Gh>
          <Line label="入ってきた曲の音量を測る" hint="ReplayGain のタグだけを書きます。音は変わりません"><Switch on={s.measure} onChange={(v) => setSetting('measure', v)} /></Line>
        </div>
        <div className="grp"><Gh>CD</Gh>
          <Line label="FLAC 圧縮レベル" hint="大きいほどファイルが小さく、取り込みが遅くなります。音は同じです">
            <FlacLevel value={s.flac_level} />
          </Line>
          <Line label="取り込みが終わったら取り出す"><Switch on={s.cd_eject} onChange={(v) => setSetting('cd_eject', v)} /></Line>
        </div>
        <div className="grp"><Gh>新しく登録するデバイスの初期値</Gh>
          <div className="path"><span className="slash">/</span>
            <input className="root" defaultValue={s.default_root} spellCheck={false} onBlur={(e) => setSetting('default_root', e.target.value)} />
            <span className="slash">/</span>
            <input className="tpl" defaultValue={s.default_template} spellCheck={false} onBlur={(e) => setSetting('default_template', e.target.value)} />
          </div>
          <div className="path" style={{ marginTop: 8 }}><span className="slash">/</span>
            <input className="tpl" defaultValue={s.default_playlist_dir} spellCheck={false} onBlur={(e) => setSetting('default_playlist_dir', e.target.value)} />
            <span className="slash" style={{ paddingRight: 8 }}>/*.m3u8</span>
          </div>
        </div>
        <BackupSection s={s} />
        <div className="grp"><Gh>このサーバー</Gh>
          <div className="stat">
            <div>データ    <b>{s._info.data_dir}</b></div>
            <div>トレイ    <b>{gb(s._info.tray_bytes)}</b></div>
            <div>空き容量  <b>{gb(s._info.free)}</b></div>
            <div>バージョン <b>{s._info.version}</b></div>
          </div>
        </div>
      </div>
    </SheetBody>
  );
}

/* The number follows the thumb; the setting is saved when it is let go. */
function FlacLevel({ value }: { value: number }) {
  const [v, setV] = useState(value);
  const commit = () => v !== value && setSetting('flac_level', v);
  return (
    <div className="range">
      <input type="range" min={0} max={8} value={v} onChange={(e) => setV(+e.target.value)} onPointerUp={commit} onKeyUp={commit} onBlur={commit} />
      <span className="num">{v}</span>
    </div>
  );
}

/* ---------------------------------------------------------------- backups */
const reloadBackups = async () => set({ backups: await api<Backup[]>('GET', '/backups') });

function BackupSection({ s }: { s: Settings }) {
  const list = useS((st) => st.backups) || [];
  const job = useS((st) => st.jobs.find((j) => j.kind === 'backup' && (j.state === 'running' || j.state === 'queued')));
  const file = useRef<HTMLInputElement>(null);
  const all = useS((st) => st.devices);
  const devs = all.filter((d) => d.registered);
  const kindLabel: Record<string, string | null> = { manual: null, auto: '自動', restore: '戻す前' };
  return (
    <div className="grp"><Gh>バックアップ</Gh>
      <Line label="自動で作る">
        <Seg options={[['off', 'しない'], ['daily', '毎日'], ['weekly', '毎週']]} value={s.backup_interval} onPick={(v) => setSetting('backup_interval', v)} />
      </Line>
      {s.backup_interval === 'off' ? null : (
        <div className="nested">
          <Line label="残す数">
            <Seg options={[[3, '3'], [7, '7'], [14, '14'], [30, '30']]} value={s.backup_keep} onPick={(v) => setSetting('backup_keep', v)} />
          </Line>
        </div>
      )}
      {/* The sizes are what one backup made now would add: the real numbers, not a description. */}
      <Line label="音楽ファイルも含める" hint={<span className="num">+{gb(s._info.music_bytes)}</span>}>
        <Switch on={s.backup_music} onChange={(v) => setSetting('backup_music', v)} />
      </Line>
      {s.backup_music && devs.length ? (
        <div className="nested">{devs.map((d) => (
          <Line key={d.id} label={<span className="bk-dev"><Dot d={d} />{d.nickname}
            <span className="num faint">{d.mounted ? gb(s._info.music_by_device[d.id!] || 0) : d.connected ? '未マウント' : '未接続'}</span></span>}>
            <Switch on={d.backup_music} onChange={async (v) => {
              await api('PATCH', `/devices/${d.id}`, { backup_music: v });
              set({ settings: await api<Settings>('GET', '/settings') }); syncState();
            }} />
          </Line>
        ))}</div>
      ) : null}
      <Line label="ジャケットも含める" hint={<span className="num">+{gb(s._info.art_bytes)}</span>}>
        <Switch on={s.backup_art} onChange={(v) => setSetting('backup_art', v)} />
      </Line>
      <Line label="圧縮">
        <Seg options={[['fast', '速い'], ['normal', '標準'], ['max', '最大']]} value={s.backup_level} onPick={(v) => setSetting('backup_level', v)} />
      </Line>
      <div className="backup-acts">
        <button className="btn outline" disabled={!!job} onClick={() => api('POST', '/backups', {}).then(syncState)}><Icon name="plus" />今すぐ作る</button>
        <button className="btn outline" onClick={() => file.current?.click()}><Icon name="upload" />ファイルを読み込む</button>
        <input ref={file} type="file" accept=".zst,application/zstd" hidden onChange={async (e) => {
          const f = e.target.files?.[0];
          e.target.value = '';
          if (!f) return;
          const fd = new FormData(); fd.append('file', f);
          const b = await api<Backup>('POST', '/backups/upload', fd);
          toast(when(b.created)); reloadBackups();
        }} />
      </div>
      {job ? (
        <div className="bprog"><span className="num">{job.detail || '準備中'}</span><div className="bar"><i style={{ width: `${job.progress * 100}%` }} /></div></div>
      ) : null}
      {list.length ? (
        <div className="blist">{list.map((b) => {
          const tracks = b.devices.reduce((n, d) => n + d.tracks, 0);
          const withMusic = b.devices.filter((d) => d.folder);
          return (
            <div key={b.name} className="brow">
              <div className="when num">{when(b.created)}{kindLabel[b.kind] ? <span className="tag">{kindLabel[b.kind]}</span> : null}</div>
              <div className="what">
                {b.devices.map((d) => (
                  // A DAP that was not mounted contributed its index only: drawn faint, without the note.
                  <span key={d.id} className={`bdev${d.folder ? '' : ' faint'}`}
                    title={`${d.nickname}: ${num(d.albums)} アルバム · ${num(d.tracks)} 曲 · ${d.playlists} プレイリスト${d.folder ? ` · 音楽 ${num(d.files)} ファイル` : ''}`}>
                    <span className="dot" style={vars({ '--c': `var(--d${d.color % 8})` })} />{d.nickname}{d.folder ? <Icon name="note" /> : null}
                  </span>
                ))}
                <span className="num faint">{num(tracks)} 曲{b.art ? ` · ジャケット ${num(b.art)}` : ''}</span>
              </div>
              <span className="size num">{gb(b.size)}</span>
              <span className="bacts">
                <a className="icon-btn" href={`/api/backups/${b.name}`} download={b.name} title="ダウンロード" aria-label="ダウンロード"><Icon name="down" /></a>
                {withMusic.length ? <TipBtn icon="send" title="音楽を DAP に書き戻す" onClick={(e) => writeBackMenu(e.currentTarget, b)} /> : null}
                <Arm className="btn outline sm" title="この時点に戻す" disabled={!b.valid} onCommit={async () => {
                  await api('POST', `/backups/${b.name}/restore`);
                  toast(`${when(b.created)} に戻しました`);
                  const st = await api<Settings>('GET', '/settings'); set({ settings: st }); applyTheme(st.theme);
                  set({ rev: -1 }); await syncState(); reloadBackups();
                }}>戻す</Arm>
                <Arm title="削除" icon="trash" onCommit={async () => { await api('DELETE', `/backups/${b.name}`); reloadBackups(); }} />
              </span>
            </div>
          );
        })}</div>
      ) : null}
      <div className="stat" style={{ marginTop: 10 }}>
        <div>保存先 <b>{s._info.backup_dir}</b></div>
        <div>空き容量 <b>{gb(s._info.backup_free)}</b></div>
      </div>
    </div>
  );
}

/* Which DAP's music, onto which mounted DAP. Copies only what the DAP does not have,
   into the same folders, so it also fills a replacement DAP. */
function writeBackMenu(anchor: HTMLElement, b: Backup) {
  popover(anchor, () => {
    const devices = useS((st) => st.devices);
    const targets = connected({ devices, dev: null, jobs: [] }).filter((d) => d.mounted);
    return <>{b.devices.filter((d) => d.folder).map((src, i) => (
      <Fragment key={src.id}>
        {i ? <div className="sep" /> : null}
        <div className="head-row"><span className="dot" style={{ ...vars({ '--c': `var(--d${src.color % 8})` }), width: 7, height: 7, display: 'inline-block', marginRight: 6 }} />
          {src.nickname} · {gb(src.bytes)} →</div>
        {targets.length ? targets.map((t) => (
          <PopRow key={t.id} lead={<Dot d={t} />} label={t.nickname} aux={<span className="aux num">{t.usage ? gb(t.usage.free) : ''}</span>}
            onClick={async () => { await api('POST', `/backups/${b.name}/write-back`, { from: src.id, to: t.id }); toast(`→ ${t.nickname}`); syncState(); }} />
        )) : <PopNote>マウント中の DAP がありません</PopNote>}
      </Fragment>
    ))}</>;
  }, { width: 280 });
}
