// DapDock web UI. Design rules live in docs/DESIGN.md; comments point at them as §n.
import { createRoot } from 'react-dom/client';
import { App } from './App';
import { api, applyTheme, isLib, S, set, syncState } from './store';
import type { Formats, Settings } from './lib/types';
import './styles.css';

async function poll() {
  try { await syncState(); } catch { /* server restarting */ }
  setTimeout(poll, document.hidden ? 4000 : 1200);
}

(async function boot() {
  try {
    const [settings, formats] = await Promise.all([api<Settings>('GET', '/settings'), api<Formats>('GET', '/formats')]);
    set({ settings, formats });
    applyTheme(settings.theme);
  } catch { /* shown by the toast */ }
  if (!isLib(S().view) && !['tray', 'cd'].includes(S().view)) set({ view: 'albums' });
  createRoot(document.getElementById('root')!).render(<App />);
  poll();
})();
