// DapDock web UI. Design rules live in docs/DESIGN.md; comments point at them as §n.
import { createRoot } from 'react-dom/client';
import { App } from './App';
import { api, applyState, applyTheme, isLib, S, set } from './store';
import type { Formats, Settings } from './lib/types';
import './styles.css';

/* The server pushes the state whenever it changes (devices, jobs, CD); there is
   nothing to poll. EventSource reconnects by itself after a server restart. A
   hidden tab lets go of its connection after a while, so a pile of open tabs
   does not use up the browser's six connections per server, and gets the
   whole state again the moment it is shown. */
let events: EventSource | null = null;
let idle = 0;
function listen() {
  clearTimeout(idle);
  if (events) return;
  events = new EventSource('/api/events');
  events.onmessage = (e) => { applyState(JSON.parse(e.data)); };
}
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) return listen();
  idle = window.setTimeout(() => { events?.close(); events = null; }, 60_000);
});

(async function boot() {
  try {
    const [settings, formats] = await Promise.all([api<Settings>('GET', '/settings'), api<Formats>('GET', '/formats')]);
    set({ settings, formats });
    applyTheme(settings.theme);
  } catch { /* shown by the toast */ }
  if (!isLib(S().view) && !['tray', 'cd'].includes(S().view)) set({ view: 'albums' });
  createRoot(document.getElementById('root')!).render(<App />);
  listen();
})();
