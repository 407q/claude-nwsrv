import { useEffect } from 'react';
import { Icon } from './icons';
import { PopoverHost } from './components/menus';
import { AlbumSheet, setAlbumArt } from './sheets/AlbumSheet';
import { DeviceSheet } from './sheets/DeviceSheet';
import { SettingsSheet } from './sheets/SettingsSheet';
import { installDrop } from './upload';
import { ActionBar, Dialog, Toast, TopBar, useLatch } from './views/Chrome';
import { AlbumsView } from './views/Albums';
import { Facet } from './views/Facet';
import { CdArtSheet, CdPage, NoDevice, Setup, TrayView } from './views/Pages';
import { PlaylistsView, PlaylistView } from './views/Playlists';
import { Sidebar } from './views/Sidebar';
import { SongsView } from './views/Songs';
import { clearSel, closePop, closeSheet, live, S, set, useCur, useS } from './store';

function Main() {
  const v = useS((s) => s.view);
  const d = useCur();
  if (v.startsWith('setup:')) return <Setup k={v.slice(6)} />;
  if (v === 'tray') return <TrayView />;
  if (v === 'cd') return <CdPage />;
  if (!d) return <NoDevice />;
  if (v === 'artists' || v === 'genres') return <Facet key={`${d.id}-${v}`} kind={v} />;
  if (v === 'songs') return <SongsView />;
  if (v === 'playlists') return <PlaylistsView />;
  if (v.startsWith('pl:')) return <PlaylistView />;
  return <AlbumsView />;
}

function SheetHost() {
  const sheet = useS((s) => s.sheet);
  // While it slides out, the sheet keeps showing what it showed.
  const shown = useLatch(sheet);
  let body = null;
  if (shown?.type === 'album') body = <AlbumSheet sh={shown} />;
  else if (shown?.type === 'device') body = <DeviceSheet id={shown.id} />;
  else if (shown?.type === 'settings') body = <SettingsSheet />;
  else if (shown?.type === 'cdart') body = <CdArtSheet />;
  return <>
    <div className={`scrim${sheet ? ' on' : ''}`} onClick={closeSheet} />
    <section className={`sheet${sheet ? ' open' : ''}`} aria-modal="true" role="dialog" inert={!sheet}>{body}</section>
  </>;
}

/* The accent is the current DAP's colour; with no DAP there is no colour (DESIGN.md §2). */
function useAccent() {
  const view = useS((s) => s.view);
  const setupColor = useS((s) => (s.view.startsWith('setup:') && s.setup ? s.setup.color : null));
  const d = useCur();
  const c = setupColor ?? d?.color;
  useEffect(() => {
    if (c == null) delete document.documentElement.dataset.accent;
    else document.documentElement.dataset.accent = String(c % 8);
  }, [c, view]);
}

function useKeys() {
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      const s = S();
      if (e.key === 'Escape') {
        if (s.pop) return closePop();
        if (s.sheet) {
          if (s.sheet.type === 'album' && s.sheet.sub) set({ sheet: { ...s.sheet, sub: null } });
          else closeSheet();
          return;
        }
        if (s.sel.size) clearSel();
      }
      if (e.key === '/' && !/INPUT|TEXTAREA/.test(document.activeElement?.tagName || '')) {
        e.preventDefault(); document.querySelector<HTMLInputElement>('.search input')?.focus();
      }
    };
    // Paste an image while an album is open: it becomes the cover.
    const paste = (e: ClipboardEvent) => {
      const s = S();
      if (s.sheet?.type !== 'album' || s.sheet.sub || /INPUT/.test(document.activeElement?.tagName || '')) return;
      if (s.sheet.src === 'device' && !live()) return;
      const f = [...(e.clipboardData?.files || [])].find((x) => x.type.startsWith('image/'));
      if (f) { e.preventDefault(); setAlbumArt(f); }
    };
    document.addEventListener('keydown', key);
    document.addEventListener('paste', paste);
    const undrop = installDrop();
    return () => { document.removeEventListener('keydown', key); document.removeEventListener('paste', paste); undrop(); };
  }, []);
}

export function App() {
  useAccent();
  useKeys();
  return <>
    <div className="app">
      <Sidebar />
      <main className="main">
        <TopBar />
        <div className="scroll" id="scroll"><Main /></div>
      </main>
    </div>
    <SheetHost />
    <div className="dropzone"><Icon name="tray" /></div>
    <Toast />
    <ActionBar />
    <PopoverHost />
    <Dialog />
  </>;
}
