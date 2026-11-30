// DapDock web UI. No build step: plain ES modules, DOM built with h().
// Design rules live in docs/DESIGN.md; comments here point at them as §n.

/* ================================================================ icons */
// 24px grid, 1.75 stroke (§5). One glyph, one idea.
const ICONS = {
  plus: '<path d="M12 5v14M5 12h14"/>',
  x: '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  eject: '<path d="M12 5l7 8H5z"/><path d="M5 18h14"/>',
  plug: '<path d="M9 3v5M15 3v5"/><path d="M7 8h10v3a5 5 0 0 1-10 0z"/><path d="M12 16v5"/>',
  sliders: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
  gear: '<path d="M10.3 3.5h3.4l.5 2.4 1.7 1 2.3-.8 1.7 3-1.8 1.6v1.9l1.8 1.6-1.7 3-2.3-.8-1.7 1-.5 2.4h-3.4l-.5-2.4-1.7-1-2.3.8-1.7-3 1.8-1.6v-1.9L4.1 9.1l1.7-3 2.3.8 1.7-1z"/><circle cx="12" cy="12" r="2.6"/>',
  disc: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.5"/>',
  library: '<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/><rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>',
  person: '<circle cx="12" cy="8.5" r="3.5"/><path d="M5 20c.8-3.6 3.6-5.5 7-5.5s6.2 1.9 7 5.5"/>',
  note: '<path d="M9 18V5.5l10-2V16"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="16.5" cy="16" r="2.5"/>',
  tag: '<path d="M3.5 12.2V4.5a1 1 0 0 1 1-1h7.7l8.3 8.3-8.7 8.7z"/><circle cx="8" cy="8" r="1.4"/>',
  list: '<path d="M9 6.5h11M9 12h11M9 17.5h11"/><circle cx="4.75" cy="6.5" r=".9"/><circle cx="4.75" cy="12" r=".9"/><circle cx="4.75" cy="17.5" r=".9"/>',
  listPlus: '<path d="M4 6.5h11M4 12h11M4 17.5h7"/><path d="M18 14.5v6M15 17.5h6"/>',
  tray: '<path d="M3.5 13.5l2.6-7.2A1.5 1.5 0 0 1 7.5 5.3h9a1.5 1.5 0 0 1 1.4 1L20.5 13.5V18a1.5 1.5 0 0 1-1.5 1.5H5A1.5 1.5 0 0 1 3.5 18z"/><path d="M3.5 13.5h4.5l1.5 2.5h5l1.5-2.5h4.5"/>',
  toTray: '<path d="M12 3.5v8M8.5 8.5L12 12l3.5-3.5"/><path d="M3.5 14.5h4.5l1.5 2.5h5l1.5-2.5h4.5V19a1 1 0 0 1-1 1H4.5a1 1 0 0 1-1-1z"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2"/>',
  upload: '<path d="M12 15V4.5M7.5 9L12 4.5 16.5 9"/><path d="M5 19.5h14"/>',
  down: '<path d="M12 4.5V15M7.5 10.5L12 15l4.5-4.5"/><path d="M5 19.5h14"/>',
  send: '<path d="M4 5v14"/><path d="M8 12h12M15.5 7.5L20 12l-4.5 4.5"/>',
  trash: '<path d="M4.5 7h15M10 11v6M14 11v6"/><path d="M6.5 7l1 12.5h9l1-12.5M9.5 7V4.5h5V7"/>',
  sync: '<path d="M19.5 12a7.5 7.5 0 0 1-13 5.1M4.5 12a7.5 7.5 0 0 1 13-5.1"/><path d="M17.5 3.5v3.5H14M6.5 20.5V17H10"/>',
  folders: '<path d="M3.5 7.5A1.5 1.5 0 0 1 5 6h4l2 2h8a1.5 1.5 0 0 1 1.5 1.5v8A1.5 1.5 0 0 1 19 19H5a1.5 1.5 0 0 1-1.5-1.5z"/><path d="M8 13.5h8M13 11l3 2.5-3 2.5"/>',
  wave: '<path d="M3 12h2M7 8v8M11 5v14M15 9v6M19 11v2M21 12h0"/>',
  left: '<path d="M14.5 6l-6 6 6 6"/>',
  right: '<path d="M9.5 6l6 6-6 6"/>',
  up: '<path d="M6 14.5l6-6 6 6"/>',
  sortUp: '<path d="M12 18V6M7.5 10.5L12 6l4.5 4.5"/>',
  sortDown: '<path d="M12 6v12M7.5 13.5L12 18l4.5-4.5"/>',
  updown: '<path d="M8 9.5l4-4 4 4M8 14.5l4 4 4-4"/>',
  globe: '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c2.5 2.6 3.5 5.4 3.5 8.5s-1 5.9-3.5 8.5c-2.5-2.6-3.5-5.4-3.5-8.5s1-5.9 3.5-8.5z"/>',
  alert: '<path d="M12 4l9 16H3z"/><path d="M12 10v4.5M12 17.2v.1"/>',
  grip: '<circle cx="9" cy="7" r=".9"/><circle cx="15" cy="7" r=".9"/><circle cx="9" cy="12" r=".9"/><circle cx="15" cy="12" r=".9"/><circle cx="9" cy="17" r=".9"/><circle cx="15" cy="17" r=".9"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>',
  moon: '<path d="M19.5 14.5A8 8 0 0 1 9.5 4.5a8 8 0 1 0 10 10z"/>',
  auto: '<circle cx="12" cy="12" r="8.5"/><path d="M12 3.5a8.5 8.5 0 0 1 0 17z" fill="currentColor" stroke="none"/>',
  usb: '<path d="M12 3v14"/><circle cx="12" cy="19" r="2"/><path d="M12 13l-4-2.5V8M12 10.5l4-2V6"/><rect x="6.8" y="6" width="2.4" height="2" rx=".4"/><circle cx="16" cy="5" r="1.2"/><path d="M10.5 4.5L12 3l1.5 1.5"/>',
};
const ic = (n, cls = '') => {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  s.setAttribute('viewBox', '0 0 24 24');
  s.setAttribute('class', `i ${cls}`);
  s.setAttribute('aria-hidden', 'true');
  s.innerHTML = ICONS[n];
  return s;
};

/* ================================================================ dom */
// replaceChildren/append would print "null"; conditional children are normal here.
for (const m of ['replaceChildren', 'append']) {
  const orig = Element.prototype[m];
  Element.prototype[m] = function (...k) { return orig.apply(this, k.flat(Infinity).filter((x) => x != null && x !== false)); };
}
function h(tag, a = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(a || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'style' && typeof v === 'object') Object.assign(el.style, v);
    else if (k === 'vars') for (const [n, x] of Object.entries(v)) el.style.setProperty(n, x);
    else if (k.startsWith('on')) el.addEventListener(k.slice(2).toLowerCase(), v);
    else if (k === 'value') el.value = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  el.append(...kids);
  return el;
}
const $ = (id) => document.getElementById(id);
const tipBtn = (icon, title, onclick, cls = 'icon-btn', extra = {}) =>
  h('button', { class: cls, title, 'aria-label': title, onclick, ...extra }, ic(icon));
const smallDot = (d, mr = 6) => h('span', { class: 'dot', style: { width: '6px', height: '6px', display: 'inline-block', marginRight: `${mr}px` }, vars: { '--c': devColor(d) } });

/* ================================================================ format */
const mmss = (s) => { s = Math.round(s || 0); const hh = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, x = s % 60;
  return (hh ? `${hh}:${String(m).padStart(2, '0')}` : `${m}`) + `:${String(x).padStart(2, '0')}`; };
const gbn = (b) => (b >= 1e12 ? (b / 1e12).toFixed(2) : b >= 1e11 ? (b / 1e9).toFixed(0) : b >= 1e9 ? (b / 1e9).toFixed(b < 1e10 ? 2 : 1) : (b / 1e6).toFixed(0));
const gb = (b) => b >= 1e12 ? `${gbn(b)} TB` : b >= 1e9 ? `${gbn(b)} GB` : b >= 1e6 ? `${gbn(b)} MB` : `${Math.max(0, Math.ceil(b / 1e3))} KB`;
const ago = (t) => { if (!t) return ''; const d = Date.now() / 1000 - t;
  if (d < 90) return 'たった今'; if (d < 3600) return `${Math.round(d / 60)}分前`;
  if (d < 86400) return `${Math.round(d / 3600)}時間前`; return `${Math.round(d / 86400)}日前`; };
const devColor = (d) => (d ? `var(--d${(d.color ?? 0) % 8})` : 'var(--fg-faint)');
const fold = (s) => (s || '').normalize('NFKC').toLowerCase();
const artSrc = (key, kind = 'thumb') => key ? `/api/art/${key}/${kind}` : null;
const fmtTag = (t) => [t.codec, t.bits && t.sample_rate ? `${t.bits}/${+(t.sample_rate / 1000).toFixed(1)}` : ''].filter(Boolean).join(' ');
const num = (n) => Number(n || 0).toLocaleString('ja-JP');

/* Audio format specs (see app/transcode.py) */
const FMT_LABEL = { flac: 'FLAC', wav: 'WAV', mp3: 'MP3', aac: 'AAC', vorbis: 'Vorbis', opus: 'Opus' };
function fmtLabel(spec) {
  if (!spec || spec === 'keep') return 'そのまま';
  if (spec === 'auto') return '既定';
  const [f, q] = spec.split(':');
  if (!q) return FMT_LABEL[f] || f;
  if (f === 'flac') return `FLAC ${q}`;
  if (f === 'vorbis') return `Vorbis ${q}`;
  if (q === 'v0') return `${FMT_LABEL[f]} V0`;
  return `${FMT_LABEL[f]} ${q}k`;
}

/* ================================================================ api */
async function api(method, path, body) {
  const opt = { method, headers: {} };
  if (body instanceof FormData) opt.body = body;
  else if (body !== undefined) { opt.body = JSON.stringify(body); opt.headers['content-type'] = 'application/json'; }
  const r = await fetch(`/api${path}`, opt);
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch {}
    toast(msg, true);
    throw new Error(msg);
  }
  return r.json();
}

let toastTimer;
function toast(msg, err = false) {
  const t = $('toast');
  t.replaceChildren(err ? ic('alert') : ic('check'), h('span', {}, msg));
  t.className = `toast show${err ? ' err' : ''}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.className = 'toast'), err ? 6000 : 2400);
}

/* Two-step destructive action (§7): first press arms, second commits. */
function arm(el, commit, ms = 2600) {
  if (el.classList.contains('armed')) { el.classList.remove('armed'); clearTimeout(el._arm); commit(); return; }
  el.classList.add('armed');
  el._arm = setTimeout(() => el.classList.remove('armed'), ms);
}

/* Popover anchored to an element (§10). One at a time; outside click closes. */
let popEl = null;
function closePop() {
  popEl?.remove(); popEl = null;
  document.querySelectorAll('[aria-expanded="true"]').forEach((e) => e.setAttribute('aria-expanded', 'false'));
}
function popover(anchor, build, { up = false, width } = {}) {
  closePop();
  const pop = h('div', { class: 'pop', role: 'menu' });
  build(pop);
  document.body.append(pop);
  const r = anchor.getBoundingClientRect();
  const w = width || Math.max(240, r.width);
  up = up || r.bottom > innerHeight - 300;   // near the bottom edge: open upwards
  pop.style.position = 'fixed';
  pop.style.width = `${w}px`;
  pop.style.left = `${Math.max(8, Math.min(r.left, innerWidth - w - 8))}px`;
  if (up) pop.style.bottom = `${innerHeight - r.top + 8}px`;
  else pop.style.top = `${r.bottom + 6}px`;
  anchor.setAttribute('aria-expanded', 'true');
  popEl = pop;
  pop.querySelector('input')?.focus();
}
document.addEventListener('mousedown', (e) => {
  if (popEl && !popEl.contains(e.target) && !e.target.closest('[aria-expanded="true"]')) closePop();
});
const popRow = (lead, label, aux, onclick, extra = {}) =>
  h('button', { class: 'row', role: 'menuitem', onclick: () => { closePop(); onclick(); }, ...extra }, lead || h('span'), h('span', {}, label), aux);

/* Format picker: formats as rows; the chosen row opens its quality steps (§15). */
function formatMenu(anchor, current, onpick, { auto = null, keep = true } = {}) {
  const cat = S.formats || {};
  const [cf, cq] = (current || 'keep').split(':');
  popover(anchor, (pop) => {
    const draw = (open) => {
      pop.replaceChildren();
      if (auto) pop.append(popRow(current === 'auto' ? ic('check') : null, '既定', h('span', { class: 'note' }, auto), () => onpick('auto')));
      if (keep) pop.append(popRow(current === 'keep' ? ic('check') : null, 'そのまま', null, () => onpick('keep')));
      if (auto || keep) pop.append(h('div', { class: 'sep' }));
      for (const [f, info] of Object.entries(cat)) {
        const on = cf === f;
        pop.append(h('button', { class: 'row', role: 'menuitem', onclick: () => {
          if (!info.q.length) { closePop(); onpick(f); return; }
          draw(f);
        } }, on ? ic('check') : h('span'), h('span', {}, info.label), h('span', { class: 'note' }, info.lossless ? '可逆' : '')));
        if (open === f && info.q.length) {
          pop.append(h('div', { class: 'qs' }, info.q.map((q) => h('button', {
            'aria-pressed': String(on && cq === q), onclick: () => { closePop(); onpick(`${f}:${q}`); },
          }, f === 'flac' ? `圧縮 ${q}` : f === 'vorbis' ? q : q === 'v0' ? 'V0' : `${q}k`))));
        }
      }
    };
    draw(cf in cat ? cf : null);
  }, { width: 260 });
}

/* ================================================================ state */
const store = (k, v) => { try { localStorage.setItem(k, v); } catch {} };
const load = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
const LIB_VIEWS = ['albums', 'artists', 'songs', 'genres', 'playlists'];
const S = {
  devices: [], jobs: [], cd: { state: 'none' }, rev: -1, trayCount: 0, settings: null, formats: null,
  dev: load('dev') || null, view: load('view') || 'albums',
  albums: [], playlists: [], tracks: [], trayList: [], pl: null, uploads: [],
  q: '', sel: new Set(), selKind: 'album', sheet: null, album: null, cdEdit: null, sigs: {}, gridEl: null,
  facet: { artists: null, genres: null }, sort: { key: 'artist', dir: 1 }, setup: null,
};
const connected = () => S.devices.filter((d) => d.registered && d.connected);
const candidates = () => S.devices.filter((d) => !d.registered);
// Unregistered volumes have no id: never let null match null.
const devById = (id) => (id ? S.devices.find((d) => d.id === id) : undefined);
const cur = () => { const d = devById(S.dev); return d && d.registered && d.connected ? d : null; };
const live = () => !!cur()?.mounted;
const cdJob = () => S.jobs.find((j) => j.lane === 'cd' && (j.state === 'running' || j.state === 'queued'));
const devJobs = (id) => S.jobs.filter((j) => j.lane === id && (j.state === 'running' || j.state === 'queued'));
const dotCls = (d) => !d || !d.registered ? 'dot new' : !d.connected ? 'dot off' : d.mounted ? 'dot' : 'dot ring';
const isLib = (v = S.view) => LIB_VIEWS.includes(v) || v.startsWith('pl:');

async function poll() {
  try { await syncState(); } catch {}
  setTimeout(poll, document.hidden ? 4000 : 1200);
}
async function syncState() {
  const st = await fetch('/api/state').then((r) => r.json());
  const prevCd = cdJob();
  Object.assign(S, { devices: st.devices, jobs: st.jobs, cd: st.cd, trayCount: st.tray });
  // The current DAP is always a connected one; without any, the library is closed (§10).
  if (!cur()) {
    const pick = connected().find((d) => d.mounted) || connected()[0];
    setDev(pick ? pick.id : null, false);
    S.rev = -1;   // the library on screen belonged to another DAP
  }
  if (S.view.startsWith('setup:') && !candidates().some((d) => d.key === S.view.slice(6))) setView(cur() ? 'albums' : 'tray', false);
  if (S.view === 'cd' && !S.cd.drive) setView(cur() ? 'albums' : 'tray', false);
  if (st.rev !== S.rev) { S.rev = st.rev; await refreshData(); }
  applyAccent();
  renderAll();
  refreshSheet();
  if (prevCd && !cdJob()) {
    const done = S.jobs.find((j) => j.id === prevCd.id);
    if (done?.state === 'done' && S.view === 'cd') setView('tray');
  }
}
async function refreshData() {
  const get = (u) => fetch(u).then((r) => (r.ok ? r.json() : null));
  const tasks = [get('/api/tray').then((x) => (S.trayList = x || []))];
  const d = cur();
  if (d) {
    tasks.push(get(`/api/devices/${d.id}/albums`).then((x) => (S.albums = x || [])));
    tasks.push(get(`/api/devices/${d.id}/playlists`).then((x) => (S.playlists = x || [])));
    if (S.view === 'songs') tasks.push(get(`/api/devices/${d.id}/tracks`).then((x) => (S.tracks = x || [])));
  } else { S.albums = []; S.playlists = []; S.tracks = []; }
  const pid = S.view.startsWith('pl:') ? S.view.slice(3) : null;
  if (pid) tasks.push(get(`/api/playlists/${pid}`).then((x) => (S.pl = x)));
  await Promise.all(tasks);
  if (pid && !S.pl) { S.view = 'playlists'; store('view', 'playlists'); }
  const pool = S.selKind === 'track' ? S.tracks : S.albums;
  for (const id of S.sel) if (!pool.some((a) => a.id === id)) S.sel.delete(id);
}
function renderAll() { renderSide(); renderTop(); renderMain(); renderActionBar(); }

/* The accent is the current DAP's colour; with no DAP there is no colour (§2). */
function applyAccent() {
  const setupColor = S.view.startsWith('setup:') && S.setup ? S.setup.color : null;
  const c = setupColor ?? cur()?.color;
  if (c == null) delete document.documentElement.dataset.accent;
  else document.documentElement.dataset.accent = String(c % 8);
}

function setDev(id, fetchNow = true) {
  if (S.dev === id) return;
  S.dev = id; store('dev', id || '');
  S.sel.clear();
  S.facet = { artists: null, genres: null };
  if (S.view.startsWith('pl:')) { S.view = 'playlists'; store('view', 'playlists'); }
  cards.clear(); S.gridEl = null;
  if (fetchNow) { S.rev = -1; syncState(); }
}
function setView(v, sync = true) {
  S.view = v; store('view', v.startsWith('setup:') ? 'albums' : v);
  S.sel.clear();
  if (v.startsWith('pl:')) S.pl = null;
  if (v.startsWith('setup:')) startSetup(v.slice(6));
  S.gridEl = null; cards.clear();
  closeSheet();
  applyAccent();
  renderAll();
  if (sync) { S.rev = -1; syncState(); }
}

/* ================================================================ sidebar */
function capBar(d, cls = 'cap') {
  if (!d?.usage?.total) return null;
  const pct = Math.min(100, (d.usage.used / d.usage.total) * 100);
  return h('div', { class: cls, style: { color: pct > 95 ? 'var(--danger)' : devColor(d) } }, h('i', { style: { width: `${pct}%` } }));
}

/* Used of total, and how many songs: the two numbers you check before adding more. */
function usageLine(d) {
  if (!d) return [];
  const busy = devJobs(d.id).find((j) => j.kind === 'scan');
  if (busy) return [h('span', { class: 'num' }, `↻ ${Math.round(busy.progress * 100)}%`)];
  if (!d.mounted) return [h('span', {}, '未マウント')];
  const u = d.usage;
  // Used space only; the hairline below shows how full, the settings show the total.
  return [h('span', { class: 'num' }, `${num(d.track_count)} 曲`),
    u ? h('span', { class: 'sep' }, '·') : null,
    u ? h('span', { class: 'num', title: `${gb(u.used)} / ${gb(u.total)}` }, gb(u.used)) : null];
}

function switcher() {
  const d = cur();
  const cands = candidates();
  if (S.view.startsWith('setup:') && S.setup) {
    // Setting up a new DAP: the switcher already shows it, in the colour being chosen.
    return h('div', { class: 'switch-dev' },
      h('button', { class: 'trigger', 'aria-haspopup': 'menu', 'aria-expanded': 'false',
        onclick: (e) => popover(e.currentTarget.parentElement, deviceMenu, { width: 272 }) },
      h('span', { class: 'dot new', style: { borderColor: `var(--d${S.setup.color})` } }),
      h('span', { class: 'who' }, h('div', { class: 'nm' }, S.setup.nickname || 'DAP'), h('div', { class: 'meta' }, h('span', {}, '初期設定'))),
      ic('updown', 'chev')));
  }
  if (!d) {
    // No DAP: the switcher still sits here, faint, and opens to show what is plugged in.
    return h('div', { class: 'switch-dev none' },
      h('button', { class: 'trigger', 'aria-haspopup': 'menu', 'aria-expanded': 'false',
        onclick: (e) => popover(e.currentTarget.parentElement, deviceMenu, { width: 272 }) },
      h('span', { class: 'dot off' }),
      h('span', { class: 'who' }, h('div', { class: 'nm' }, cands.length ? '新しい DAP' : 'DAP なし'),
        h('div', { class: 'meta' }, cands.length ? h('span', {}, `${cands.length} 台が接続中`) : null)),
      ic('updown', 'chev')));
  }
  const trigger = h('button', { class: 'trigger', 'aria-haspopup': 'menu', 'aria-expanded': 'false',
    onclick: (e) => popover(e.currentTarget.parentElement, deviceMenu, { width: 272 }) },
  h('span', { class: dotCls(d), vars: { '--c': devColor(d) } }),
  h('span', { class: 'who' },
    h('div', { class: 'nm' }, d.nickname || d.model),
    h('div', { class: 'meta' }, usageLine(d)),
    capBar(d)),
  ic('updown', 'chev'));
  // The eject position remounts when unmounted: same place, opposite action.
  const side = d.mounted ? tipBtn('eject', '取り外す', () => unmount(d)) : tipBtn('plug', 'マウント', () => mount(d));
  return h('div', { class: 'switch-dev' }, trigger, side);
}

function deviceMenu(pop) {
  const reg = connected();
  const cand = candidates().sort((a, b) => b.likely_dap - a.likely_dap);
  pop.append(reg.map((d) => popRow(h('span', { class: dotCls(d), vars: { '--c': devColor(d) } }),
    d.nickname, d.id === S.dev ? ic('check') : h('span', { class: 'aux num' }, d.mounted && d.usage ? gb(d.usage.free) : '未マウント'),
    () => { setDev(d.id); if (!isLib()) setView('albums'); })));
  if (cand.length) {
    if (reg.length) pop.append(h('div', { class: 'sep' }));
    pop.append(cand.map((d) => popRow(h('span', { class: 'dot new' }),
      [d.vendor, d.model].filter(Boolean).join(' ') || d.label || 'USB', ic('right'), () => setView(`setup:${d.key}`), { class: 'row new' })));
  }
  if (cur()) pop.append(h('div', { class: 'sep' }), popRow(ic('sliders'), `${cur().nickname} の設定`, null, () => openDevice(cur().id)));
  if (!reg.length && !cand.length) pop.append(h('div', { class: 'row', style: { color: 'var(--fg-faint)' } }, h('span', { class: 'dot off' }), 'USB で DAP を接続してください'));
}

function navItem(icon, label, view, count, enabled = true) {
  const on = enabled && (S.view === view || (view === 'playlists' && S.view.startsWith('pl:')));
  return h('button', { class: 'item', 'aria-current': on ? 'true' : 'false', disabled: !enabled, onclick: () => setView(view) },
    icon, h('span', { class: 'name' }, label), h('span', { class: 'count num' }, count || ''));
}

function renderSide(force = false) {
  const d = cur();
  const sig = JSON.stringify([S.devices.map((x) => [x.id, x.key, x.nickname, x.color, x.mounted, x.connected, x.track_count, x.usage && Math.round(x.usage.used / 1e8)]),
    S.dev, S.view, S.albums.length, S.playlists.length, S.trayCount, S.uploads.length, S.cd.state, S.cd.drive,
    S.cd.releases?.[0]?.title, S.cdEdit?.over?.title, S.setup?.color, S.setup?.nickname, S.jobs.map((j) => [j.id, j.state, Math.round(j.progress * 50)])]);
  if (!force && sig === S.sigs.side) return;
  S.sigs.side = sig;
  const artists = new Set(S.albums.map((a) => a.display_artist)).size;
  const genres = new Set(S.albums.map((a) => a.genre).filter(Boolean)).size;
  $('side').replaceChildren(
    switcher(),
    h('nav', { class: 'nav' },
      navItem(ic('library'), 'アルバム', 'albums', d ? S.albums.length : '', !!d),
      navItem(ic('person'), 'アーティスト', 'artists', d ? artists : '', !!d),
      navItem(ic('note'), '曲', 'songs', d ? d.track_count : '', !!d),
      navItem(ic('tag'), 'ジャンル', 'genres', d ? genres : '', !!d),
      navItem(ic('list'), 'プレイリスト', 'playlists', d ? S.playlists.length : '', !!d)),
    h('nav', { class: 'nav' },
      navItem(ic('tray'), 'トレイ', 'tray', S.trayCount + S.uploads.length),
      S.cd.drive ? navItem(ic('disc', cdJob() ? 'spin' : ''), S.cd.state === 'disc' ? (cdTitle() || 'CD') : 'CD', 'cd', S.cd.tracks ? S.cd.tracks.length : '') : null),
    h('div', { class: 'spacer' }),
    renderJobs(),
    h('div', { class: 'side-foot' }, tipBtn('gear', '設定', openSettings, 'icon-btn lg')),
  );
}

function cdTitle() {
  const r = S.cd.releases?.[S.cdEdit?.rel ?? 0];
  return S.cdEdit?.over?.title || r?.title || '';
}

function renderJobs() {
  const now = Date.now() / 1000;
  const list = S.jobs.filter((j) => j.state !== 'done' || now - (j.finished || now) < 4);
  if (!list.length) return null;
  const label = { scan: '読み込み', transfer: '転送', write: '書き込み', rip: '取り込み', convert: '変換', reorganize: 'フォルダの整理' };
  return h('div', { class: 'jobs' }, list.map((j) => {
    const d = devById(j.device_id || j.lane);
    const src = devById(j.source_id);
    return h('div', { class: `job ${j.state}`, title: j.error || '' },
      // A transfer shows two dots: from → to, in device colours.
      h('span', { class: 't' }, src ? smallDot(src, 2) : null, d ? smallDot(d) : null,
        j.kind === 'convert' || j.kind === 'reorganize' ? `${label[j.kind]} ${j.title || ''}` : (j.title || label[j.kind] || '')),
      j.state === 'error'
        ? tipBtn('x', '閉じる', () => api('DELETE', `/jobs/${j.id}`).then(syncState))
        : j.state === 'done' ? h('span', { style: { color: 'var(--ok)', display: 'flex' } }, ic('check'))
          : h('span', { class: 'num' }, `${Math.round(j.progress * 100)}`),
      h('div', { class: 'bar' }, h('i', { style: { width: `${j.progress * 100}%` } })));
  }));
}

/* ================================================================ top bar */
function renderTop() {
  const d = cur();
  const sig = JSON.stringify([S.view, d?.id, d?.mounted, S.trayList.length]);
  if (sig === S.sigs.top) return;
  S.sigs.top = sig;
  const top = $('top');
  const searchable = isLib() && d && S.view !== 'playlists';
  const search = top.querySelector('.search') || h('label', { class: 'search' }, ic('search'),
    h('input', { type: 'search', placeholder: '/', 'aria-label': '検索', oninput: (e) => { S.q = e.target.value; renderMain(true); } }));
  search.style.visibility = searchable ? 'visible' : 'hidden';
  const away = d && !d.mounted && isLib()
    ? h('span', { class: 'away' }, h('span', { class: dotCls(d), vars: { '--c': devColor(d) } }), '未マウント · 閲覧のみ',
      h('button', { class: 'btn outline', style: 'height:28px;margin-left:6px', onclick: () => mount(d) }, ic('plug'), 'マウント'))
    : null;
  const writeAll = S.view === 'tray' && S.trayList.length > 1 && live()
    ? h('button', { class: 'btn outline', onclick: async () => { for (const a of S.trayList) await api('POST', `/tray/${a.id}/commit`, { device: S.dev }); syncState(); } },
      ic('down'), 'すべて書き込む')
    : null;
  top.replaceChildren(search, h('div', { class: 'spacer' }), away, writeAll,
    h('button', { class: 'btn primary square', title: 'ファイルを追加', 'aria-label': 'ファイルを追加', onclick: (e) => pickFiles(e.shiftKey) }, ic('plus')));
}

/* ================================================================ main */
function renderMain(force = false) {
  const v = S.view;
  if (v.startsWith('setup:')) return renderSetup(force);
  if (v === 'tray') return renderTray(force);
  if (v === 'cd') return renderCDPage(force);
  if (!cur()) return renderNoDevice();
  if (v === 'artists' || v === 'genres') return renderFacet(v, force);
  if (v === 'songs') return renderSongs(force);
  if (v === 'playlists') return renderPlaylists(force);
  if (v.startsWith('pl:')) return renderPlaylist(force);
  return renderGrid();
}

function page(cls, ...kids) {
  S.gridEl = null;
  $('scroll').replaceChildren(h('div', { class: cls }, ...kids));
}

/* No DAP connected: say so plainly, and offer what can still be done (§16). */
function renderNoDevice() {
  const cands = candidates();
  const sig = JSON.stringify(['nodev', cands.map((c) => c.key), S.cd.drive]);
  if (sig === S.sigs.main && $('scroll').querySelector('.state')) return;
  S.sigs.main = sig;
  page('state',
    h('div', { class: 'mark' }, ic('usb')),
    h('h2', {}, cands.length ? '新しい DAP が見つかりました' : 'DAP が接続されていません'),
    cands.length ? h('div', { class: 'cands' }, cands.map((c) => h('button', { class: 'cand', onclick: () => setView(`setup:${c.key}`) },
      h('span', { class: 'dot new' }),
      h('span', {}, h('div', { class: 't' }, [c.vendor, c.model].filter(Boolean).join(' ') || c.label || 'USB'),
        h('div', { class: 's num' }, [c.fstype, c.label, c.size ? gb(c.size) : ''].filter(Boolean).join(' · '))),
      ic('right')))) : null,
    h('div', { class: 'acts' },
      h('button', { class: 'btn outline', onclick: () => setView('tray') }, ic('tray'), 'トレイ'),
      S.cd.drive ? h('button', { class: 'btn outline', onclick: () => setView('cd') }, ic('disc'), 'CD') : null));
}

/* ---------------------------------------------------------------- setup a new DAP */
const TOKENS = ['{albumartist}', '{album}', '{discprefix}', '{track:02}', '{title}', '{artist}', '{year}', '{genre}', '{disc}'];

function startSetup(key) {
  const c = S.devices.find((d) => d.key === key);
  if (!c) return;
  const st = S.settings || {};
  S.setup = { key, nickname: c.model || c.label || 'DAP', color: registeredCount() % 8, default_format: 'keep', convert_uploads: false,
    music_root: st.default_root || 'Music', path_template: st.default_template || '{albumartist}/{album}/{discprefix}{track:02} {title}',
    playlist_dir: st.default_playlist_dir || 'Playlists', playlist_ext: 'm3u8', playlist_enc: 'utf-8', playlist_paths: 'relative', playlist_sep: '/',
    max_rate: 0, max_bits: 0 };
}
const registeredCount = () => S.devices.filter((d) => d.registered).length;

function renderSetup(force) {
  const key = S.view.slice(6);
  const c = S.devices.find((d) => d.key === key);
  if (!S.setup || S.setup.key !== key) startSetup(key);
  const s = S.setup;
  if (!c || !s) return;
  if (!force && S.sigs.main === `setup:${key}` && $('scroll').querySelector('.setup')) return;
  S.sigs.main = `setup:${key}`;
  const repaint = () => { applyAccent(); renderSetup(true); renderSide(true); };
  const name = h('input', { class: 'ed h1', value: s.nickname, placeholder: 'DAP', spellcheck: 'false', 'aria-label': '名前',
    oninput: (e) => { s.nickname = e.target.value; renderSide(true); } });
  page('setup',
    h('div', { class: 'settings' },
      h('div', { class: 'grp' },
        h('div', { class: 'dhead', vars: { '--c': `var(--d${s.color})` } },
          h('span', { class: 'big dot', vars: { '--c': `var(--d${s.color})` } }),
          h('div', {}, name, h('div', { class: 'sub' }, [c.vendor, c.model].filter(Boolean).join(' '),
            h('span', { class: 'faint num' }, `  ${[c.fstype, c.label, c.size ? gb(c.size) : ''].filter(Boolean).join(' · ')}`)))),
        h('div', { class: 'section swatches' }, Array.from({ length: 8 }, (_, i) =>
          h('button', { class: 'sw', vars: { '--c': `var(--d${i})` }, 'aria-pressed': String(s.color === i), 'aria-label': `色 ${i + 1}`,
            onclick: () => { s.color = i; s.nickname = name.value; repaint(); } })))),
      formatSection(s, (k, v) => { s[k] = v; s.nickname = name.value; repaint(); }),
      pathSection(s, (k, v) => { s[k] = v; }, null),
      playlistSection(s, (k, v) => { s[k] = v; s.nickname = name.value; repaint(); }, null)),
    h('div', { class: 'go' },
      h('button', { class: 'btn primary', onclick: async () => {
        const r = await api('POST', '/devices', { ...s, nickname: name.value || s.nickname });
        S.setup = null; S.dev = null;
        await syncState();
        setDev(r.id); setView('albums');
      } }, h('span', {}, 'このデバイスで始める'), ic('right'))));
  name.focus();
}

/* Shared settings blocks: used on the setup page and in device settings. */
function formatSection(d, set) {
  return h('div', { class: 'grp' }, gh('保存形式'),
    line('書き込むときの形式', null,
      h('button', { class: `fmt${d.default_format !== 'keep' ? ' set' : ''}`, style: 'height:30px;font-size:13px;padding:0 10px', onclick: (e) => formatMenu(e.currentTarget, d.default_format, (v) => set('default_format', v)) },
        fmtLabel(d.default_format), ic('updown'))),
    // Belongs to the format above: said by indentation, not by a sentence (§18).
    d.default_format === 'keep' ? null : h('div', { class: 'nested' },
      line('アップロードしたファイルを既定でこの形式に変換', null, switchEl(d.convert_uploads, (v) => set('convert_uploads', v)))),
    line('再生できる上限', null, h('div', { class: 'row-inline', style: 'gap:6px' },
      seg([[0, 'なし'], [44100, '44.1'], [48000, '48'], [96000, '96'], [192000, '192']], d.max_rate || 0, (v) => set('max_rate', v), 'kHz'),
      seg([[0, 'なし'], [16, '16'], [24, '24']], d.max_bits || 0, (v) => set('max_bits', v), 'bit'))));
}

function pathSection(d, set, deviceId) {
  const root = h('input', { class: 'root', value: d.music_root, spellcheck: 'false', 'aria-label': 'ルート' });
  const tpl = h('input', { class: 'tpl', value: d.path_template, spellcheck: 'false', 'aria-label': 'テンプレート' });
  const preview = h('div', { class: 'preview' });
  const moves = h('span', { class: 'num moves' });
  const alignBtn = deviceId ? h('button', { class: 'btn outline', disabled: true, onclick: async () => { await api('POST', `/devices/${deviceId}/reorganize`); syncState(); } },
    ic('folders'), 'そろえる', moves) : null;
  let t;
  const refresh = () => {
    clearTimeout(t);
    t = setTimeout(async () => {
      const body = { music_root: root.value, path_template: tpl.value };
      const r = await api('POST', `/devices/${deviceId || '_'}/preview`, body);
      preview.replaceChildren(r.paths.map((p) => h('div', {}, h('span', { class: 'root' }, '/'), p)));
      if (alignBtn) {
        // How many tracks would move: the number says what a sentence used to (§18).
        const { moves: n } = await api('POST', `/devices/${deviceId}/reorganize/preview`, body);
        moves.textContent = n ? String(n) : '';
        alignBtn.disabled = !n || !devById(deviceId)?.mounted;
      }
    }, 200);
  };
  [root, tpl].forEach((i) => {
    i.addEventListener('input', () => { refresh(); if (!deviceId) { set('music_root', root.value); set('path_template', tpl.value); } });
    i.addEventListener('change', () => { set('music_root', root.value); set('path_template', tpl.value); });
    i.addEventListener('keydown', (e) => e.key === 'Enter' && i.blur());
  });
  refresh();
  return h('div', { class: 'grp' }, gh('音楽ファイルの置き場所'),
    h('div', { class: 'path' }, h('span', { class: 'slash' }, '/'), root, h('span', { class: 'slash' }, '/'), tpl),
    h('div', { class: 'tokens' }, TOKENS.map((tok) => h('button', { class: 'token', onclick: () => {
      const s = tpl.selectionStart ?? tpl.value.length, e = tpl.selectionEnd ?? s;
      tpl.value = tpl.value.slice(0, s) + tok + tpl.value.slice(e);
      tpl.focus(); tpl.setSelectionRange(s + tok.length, s + tok.length);
      refresh(); set('path_template', tpl.value);
    } }, tok))),
    preview,
    deviceId ? h('div', { style: 'margin-top:12px' }, line('すべての曲を現在のフォルダ構造にそろえる', null, alignBtn)) : null);
}

/* One entry exactly as it would be written, for the current settings (§18). */
function playlistEntry(d, path) {
  let rel;
  if (d.playlist_paths === 'absolute') rel = `/${path}`;
  else {
    const dir = (d.playlist_dir || '').split('/').filter(Boolean);
    const parts = path.split('/');
    let i = 0;
    while (i < dir.length && i < parts.length - 1 && dir[i].toLowerCase() === parts[i].toLowerCase()) i++;
    rel = [...Array(dir.length - i).fill('..'), ...parts.slice(i)].join('/');
  }
  return d.playlist_sep === '\\' ? rel.replaceAll('/', '\\') : rel;
}

function playlistSection(d, set, deviceId) {
  const pld = h('input', { class: 'tpl', value: d.playlist_dir, spellcheck: 'false', 'aria-label': 'プレイリストのフォルダ',
    onchange: (e) => set('playlist_dir', e.target.value), onkeydown: (e) => e.key === 'Enter' && e.target.blur() });
  const sample = h('div', { class: 'preview' });
  api('POST', `/devices/${deviceId || '_'}/preview`, { music_root: d.music_root, path_template: d.path_template }).then((r) => {
    const enc = { 'utf-8': 'UTF-8', 'utf-8-sig': 'UTF-8 BOM', cp932: 'Shift_JIS' }[d.playlist_enc];
    sample.replaceChildren(
      h('div', { class: 'root' }, `/${[d.playlist_dir, `*.${d.playlist_ext}`].filter(Boolean).join('/')} · ${enc} · CRLF`),
      r.paths.slice(0, 1).map((p) => h('div', {}, playlistEntry(d, p))));
  }).catch(() => {});
  return h('div', { class: 'grp' }, gh('プレイリストの書き方'),
    h('div', { class: 'path' }, h('span', { class: 'slash' }, '/'), pld, h('span', { class: 'slash', style: 'padding-right:8px' }, `/*.${d.playlist_ext}`)),
    h('div', { style: 'margin-top:8px' },
      line('拡張子', null, seg([['m3u8', '.m3u8'], ['m3u', '.m3u']], d.playlist_ext, (v) => set('playlist_ext', v))),
      line('文字コード', null, seg([['utf-8', 'UTF-8'], ['utf-8-sig', 'UTF-8 BOM'], ['cp932', 'Shift_JIS']], d.playlist_enc, (v) => set('playlist_enc', v))),
      line('パス', null, seg([['relative', '相対'], ['absolute', '絶対']], d.playlist_paths, (v) => set('playlist_paths', v))),
      line('区切り', null, seg([['/', '/'], ['\\', '\\']], d.playlist_sep, (v) => set('playlist_sep', v)))),
    sample);
}

/* ---------------------------------------------------------------- albums grid */
const cards = new Map();

function coverEl(key, kind = 'thumb') {
  return key ? h('img', { src: artSrc(key, kind), alt: '', loading: 'lazy', draggable: 'false' })
    : h('div', { class: 'placeholder-art' }, ic('disc'));
}

function toggleSel(id, kind = 'album') {
  if (S.selKind !== kind) { S.sel.clear(); S.selKind = kind; }
  S.sel.has(id) ? S.sel.delete(id) : S.sel.add(id);
  renderMain(true); renderActionBar();
}

function makeCard() {
  const el = h('div', { class: 'card' });
  el.addEventListener('click', (e) => {
    if (e.target.closest('.pick')) return;
    // While something is selected, clicking keeps selecting (§6).
    if ((S.sel.size && S.selKind === 'album') || e.metaKey || e.ctrlKey || e.shiftKey) toggleSel(el._id);
    else openAlbum(el._id);
  });
  return el;
}

function updateCard(el, a) {
  el._id = a.id;
  const on = S.selKind === 'album' && S.sel.has(a.id);
  const sig = JSON.stringify([a.title, a.display_artist, a.art, on]);
  if (el._sig === sig) return;
  el._sig = sig;
  el.className = `card${on ? ' sel' : ''}`;
  el.replaceChildren(
    h('div', { class: 'cv' }, coverEl(a.art),
      h('button', { class: 'pick', 'aria-label': '選択', 'aria-pressed': String(on), onclick: () => toggleSel(a.id) }, ic('check'))),
    h('div', { class: 'meta' }, h('div', { class: 't' }, a.title || '—'), h('div', { class: 'a' }, a.display_artist || '')));
}

function fillGrid(grid, list, keyed = true) {
  grid.classList.toggle('selecting', S.sel.size > 0 && S.selKind === 'album');
  if (!keyed) { grid.replaceChildren(list.map((a) => { const el = makeCard(); updateCard(el, a); return el; })); return; }
  const keep = new Set(list.map((a) => a.id));
  for (const [id, el] of cards) if (!keep.has(id)) { el.remove(); cards.delete(id); }
  let prev = null;
  for (const a of list) {
    let el = cards.get(a.id);
    if (!el) { el = makeCard(); cards.set(a.id, el); }
    updateCard(el, a);
    const want = prev ? prev.nextSibling : grid.firstChild;
    if (want !== el) grid.insertBefore(el, want);
    prev = el;
  }
}

function renderGrid() {
  const scroll = $('scroll');
  const d = cur();
  if (!S.gridEl || !scroll.contains(S.gridEl)) {
    S.gridEl = h('div', { class: 'grid' });
    cards.clear();
    scroll.replaceChildren(S.gridEl);
  }
  const grid = S.gridEl;
  const q = fold(S.q);
  const list = S.albums.filter((a) => !q || fold(`${a.title} ${a.display_artist} ${a.year} ${a.genre}`).includes(q));
  if (!S.albums.length) {
    const scanning = devJobs(d.id).some((j) => j.kind === 'scan');
    if (!grid.querySelector('.empty') || grid._scan !== scanning) {
      grid._scan = scanning;
      cards.clear();
      grid.replaceChildren(h('button', { class: 'empty', style: { gridColumn: '1 / -1' }, onclick: () => (scanning ? null : pickFiles()) },
        scanning ? ic('sync', 'spin') : ic('upload'), h('span', {}, scanning ? '読み込み中' : 'ファイルやフォルダをドロップ')));
    }
    return;
  }
  grid.querySelector('.empty')?.remove();
  fillGrid(grid, list);
}

/* ---------------------------------------------------------------- artists / genres */
function renderFacet(kind, force) {
  const keyOf = kind === 'artists' ? (a) => a.display_artist || '—' : (a) => a.genre || '—';
  const groups = new Map();
  const q = fold(S.q);
  for (const a of S.albums) {
    const k = keyOf(a);
    if (q && !fold(`${k} ${a.title}`).includes(q)) continue;
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(a);
  }
  const names = [...groups.keys()].sort((x, y) => (x === '—') - (y === '—') || x.localeCompare(y, 'ja'));
  let sel = S.facet[kind];
  if (!groups.has(sel)) sel = S.facet[kind] = names[0] || null;
  const sig = JSON.stringify([kind, sel, names, S.albums.map((a) => [a.id, a.art, a.title]), S.sel.size, [...S.sel]]);
  if (!force && sig === S.sigs.main && $('scroll').querySelector('.facet')) return;
  S.sigs.main = sig;
  const albums = sel ? groups.get(sel) : [];
  const tracks = albums.reduce((s, a) => s + a.track_count, 0);
  const grid = h('div', { class: 'grid' });
  fillGrid(grid, albums, false);
  page('facet',
    h('div', { class: 'list' }, names.map((n) => h('button', { class: 'item', 'aria-current': String(n === sel),
      onclick: () => { S.facet[kind] = n; renderFacet(kind, true); } },
    h('span', { class: 'name' }, n === '—' ? (kind === 'genres' ? 'ジャンルなし' : '—') : n), h('span', { class: 'count num' }, groups.get(n).length)))),
    h('div', {},
      sel ? h('div', { class: 'fh' }, h('h3', {}, sel === '—' ? (kind === 'genres' ? 'ジャンルなし' : '—') : sel),
        h('div', { class: 'facts' }, h('span', { class: 'num' }, `${albums.length} アルバム`), h('span', { class: 'sep' }, '·'), h('span', { class: 'num' }, `${tracks} 曲`))) : null,
      grid));
}

/* ---------------------------------------------------------------- songs */
function renderSongs(force) {
  const q = fold(S.q);
  const { key, dir } = S.sort;
  const val = (t) => key === 'title' ? t.title : key === 'album' ? t.album : key === 'duration' ? t.duration
    : key === 'format' ? t.codec : (t.artist || t.albumartist);
  let list = S.tracks.filter((t) => !q || fold(`${t.title} ${t.artist} ${t.albumartist} ${t.album} ${t.genre}`).includes(q));
  list = list.slice().sort((a, b) => {
    const x = val(a), y = val(b);
    const c = typeof x === 'number' ? x - y : String(x).localeCompare(String(y), 'ja');
    return c * dir || a.album.localeCompare(b.album, 'ja') || a.disc - b.disc || a.track - b.track;
  });
  const sig = JSON.stringify([S.tracks.length, S.rev, q, key, dir, S.selKind === 'track' ? [...S.sel] : []]);
  if (!force && sig === S.sigs.main && $('scroll').querySelector('.songs')) return;
  S.sigs.main = sig;
  const selecting = S.selKind === 'track' && S.sel.size > 0;
  const head = (k, label, cls = '') => h('span', { class: cls }, h('button', { 'aria-sort': key === k ? (dir > 0 ? 'ascending' : 'descending') : null,
    onclick: () => { S.sort = { key: k, dir: key === k ? -dir : 1 }; renderSongs(true); } }, label, key === k ? ic(dir > 0 ? 'sortUp' : 'sortDown') : null));
  const shown = list.slice(0, 2000);
  page(`songs${selecting ? ' selecting' : ''}`,
    h('div', { class: 'sr head' }, h('span'), h('span'), head('title', 'タイトル'), head('artist', 'アーティスト', 's'), head('album', 'アルバム', 's'), head('format', '形式', 's'), head('duration', '時間', 'dur')),
    shown.map((t) => {
      const on = S.selKind === 'track' && S.sel.has(t.id);
      return h('div', { class: `sr${on ? ' sel' : ''}`, onclick: (e) => {
        if (e.target.closest('.t')) { openTrack(t.album_id, t.id); return; }
        toggleSel(t.id, 'track');
      } },
      h('span', { class: 'ck' }, ic('check')),
      h('div', { class: 'th' }, coverEl(t.art || t.album_art)),
      h('div', { class: 't' }, t.title),
      h('div', { class: 's' }, t.artist || t.albumartist),
      h('div', { class: 's' }, t.album),
      h('span', { class: 'tag' }, fmtTag(t)),
      h('span', { class: 'dur num' }, mmss(t.duration)));
    }),
    list.length > shown.length ? h('div', { class: 'sub', style: 'padding:16px 0' }, `他 ${num(list.length - shown.length)} 曲 · 検索で絞り込めます`) : null);
}

/* ---------------------------------------------------------------- playlists */
function mosaic(keys) {
  const ks = [...new Set(keys.filter(Boolean))].slice(0, 4);
  if (ks.length < 4) {
    return h('div', { class: 'mosaic one' }, ks[0] ? h('img', { src: artSrc(ks[0]), alt: '' }) : h('div', { class: 'placeholder-art' }, ic('list')));
  }
  return h('div', { class: 'mosaic' }, ks.map((k) => h('img', { src: artSrc(k), alt: '' })));
}

function renderPlaylists(force) {
  const sig = JSON.stringify([S.playlists, live()]);
  if (!force && sig === S.sigs.main && $('scroll').querySelector('.pgrid')) return;
  S.sigs.main = sig;
  const newCard = live() ? h('button', { class: 'pcard new', onclick: (e) => newPlaylist(e.currentTarget) },
    h('div', { class: 'mosaic one' }, ic('plus')), h('div', { class: 't' }, '新しいプレイリスト'), h('div', { class: 'a' }, ' ')) : null;
  page('pgrid', newCard, S.playlists.map((p) => h('button', { class: 'pcard', onclick: () => setView(`pl:${p.id}`) },
    mosaic(p.arts || []), h('div', { class: 't' }, p.name),
    h('div', { class: 'a' }, h('span', { class: 'num' }, `${p.count} 曲 · ${mmss(p.duration)}`),
      p.missing ? h('span', { style: 'color:var(--warn)' }, ` · ! ${p.missing}`) : null))));
}

function renderPlaylist(force) {
  const p = S.pl;
  const scroll = $('scroll');
  if (!p) return;
  const sig = JSON.stringify([p, live(), S.q]);
  if (!force && sig === S.sigs.main && scroll.querySelector('.pl-page')) return;
  if (scroll.contains(document.activeElement) && document.activeElement.tagName === 'INPUT') return;
  S.sigs.main = sig;
  const items = p.items;
  const dur = items.reduce((s, i) => s + (i.duration || 0), 0);
  const missing = items.filter((i) => !i.track_id).length;
  const ro = !live();
  const order = () => items.map((i) => i.pos);
  const save = async (seq) => { S.pl = await api('PATCH', `/playlists/${p.id}`, { order: seq }); renderPlaylist(true); syncState(); };
  let dragFrom = null;
  const q = fold(S.q);
  const rows = items.map((it, idx) => {
    if (q && !fold(`${it.title} ${it.artist} ${it.album} ${it.albumartist} ${it.raw}`).includes(q)) return null;
    const row = h('div', { class: `pr${it.track_id ? '' : ' missing'}`, draggable: ro ? 'false' : 'true' },
      h('span', { class: 'grip' }, ro ? null : ic('grip')),
      h('span', { class: 'pos num' }, idx + 1),
      h('div', { class: 'th' }, it.track_id ? coverEl(it.art || it.album_art) : ic('alert')),
      h('div', { class: 't', title: it.track_id ? '' : '見つかりません' }, it.track_id ? it.title : it.raw),
      h('div', { class: 's artist' }, it.track_id ? (it.artist || it.albumartist) : ''),
      h('div', { class: 's album link', onclick: () => it.album_id && openAlbum(it.album_id) }, it.album || ''),
      h('span', { class: 'dur num' }, it.track_id ? mmss(it.duration) : ''),
      ro ? h('span') : h('button', { class: 'icon-btn danger rm', title: '外す', 'aria-label': '外す',
        onclick: (e) => arm(e.currentTarget, () => save(order().filter((x) => x !== it.pos))) }, ic('x')));
    if (!ro) {
      row.addEventListener('dragstart', (e) => { dragFrom = idx; row.classList.add('dragging'); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', ''); });
      row.addEventListener('dragend', () => row.classList.remove('dragging'));
      row.addEventListener('dragover', (e) => {
        if (dragFrom == null) return;
        e.preventDefault();
        const r = row.getBoundingClientRect(); const top = e.clientY < r.top + r.height / 2;
        row.classList.toggle('over-top', top); row.classList.toggle('over-bot', !top);
      });
      row.addEventListener('dragleave', () => row.classList.remove('over-top', 'over-bot'));
      row.addEventListener('drop', (e) => {
        e.preventDefault();
        const top = row.classList.contains('over-top');
        row.classList.remove('over-top', 'over-bot');
        if (dragFrom == null) return;
        const seq = order(); const [m] = seq.splice(dragFrom, 1);
        let to = idx + (top ? 0 : 1); if (dragFrom < to) to--;
        seq.splice(to, 0, m); dragFrom = null;
        save(seq);
      });
    }
    return row;
  });
  const name = ed(p.name, 'プレイリスト', 'h1', async (v) => { S.pl = await api('PATCH', `/playlists/${p.id}`, { name: v }); syncState(); });
  page(`page pl-page${ro ? ' readonly' : ''}`,
    h('button', { class: 'back', onclick: () => setView('playlists') }, ic('left'), 'プレイリスト'),
    h('div', { class: 'phead' }, mosaic(items.map((i) => i.album_art)),
      h('div', { class: 'fields' }, name,
        h('div', { class: 'facts' }, h('span', { class: 'num' }, items.length), h('span', { class: 'sep' }, '·'), h('span', { class: 'num' }, mmss(dur)),
          missing ? h('span', { class: 'tag', style: { color: 'var(--warn)' }, title: '見つからない曲' }, `! ${missing}`) : null,
          h('span', { class: 'tag' }, p.path))),
      h('div', { class: 'acts' },
        h('button', { class: 'btn outline', disabled: ro || !items.length, onclick: (e) => transferMenu(e.currentTarget, { playlists: [p.id] }) }, ic('send'), '転送'),
        ro ? null : h('button', { class: 'icon-btn lg danger', title: 'プレイリストを削除', 'aria-label': 'プレイリストを削除',
          onclick: (e) => arm(e.currentTarget, async () => { await api('DELETE', `/playlists/${p.id}`); setView('playlists'); }) }, ic('trash')))),
    items.length ? h('div', { class: 'ptable' },
      h('div', { class: 'pr thead' }, h('span'), h('span', { class: 'pos' }, '#'), h('span'), h('span', {}, 'タイトル'),
        h('span', { class: 's artist' }, 'アーティスト'), h('span', { class: 's album' }, 'アルバム'), h('span'), h('span')),
      rows)
      : h('div', { class: 'state', style: 'min-height:40vh' }, h('div', { class: 'mark' }, ic('listPlus')),
        h('div', { class: 'acts' }, h('button', { class: 'btn outline', onclick: () => setView('albums') }, ic('library'), 'アルバム'),
          h('button', { class: 'btn outline', onclick: () => setView('songs') }, ic('note'), '曲'))));
}

/* ---------------------------------------------------------------- selection action bar */
function renderActionBar() {
  const bar = $('actionbar');
  const n = S.sel.size;
  const show = n > 0 && ['albums', 'artists', 'genres', 'songs'].includes(S.view);
  bar.classList.toggle('on', show);
  if (!show) return;
  const ids = [...S.sel];
  const tracks = S.selKind === 'track';
  const what = tracks ? { tracks: ids } : { albums: ids };
  const plWhat = tracks ? { track_ids: ids } : { album_ids: ids };
  bar.replaceChildren(
    h('span', { class: 'n num' }, n),
    h('button', { class: 'btn go', disabled: !live(), onclick: (e) => transferMenu(e.currentTarget, what) }, ic('send'), '転送'),
    h('button', { class: 'btn', disabled: !live(), onclick: (e) => playlistMenu(e.currentTarget, plWhat) }, ic('listPlus'), 'プレイリスト'),
    h('button', { class: 'btn', disabled: !live(), onclick: (e) => formatMenu(e.currentTarget, '', async (spec) => {
      if (tracks) for (const id of ids) await api('POST', `/tracks/${id}/convert`, { format: spec });
      else for (const id of ids) await api('POST', `/albums/${id}/convert`, { format: spec });
      S.sel.clear(); renderAll(); syncState();
    }, { keep: false }) }, ic('wave'), '形式'),
    h('span', { class: 'div' }),
    h('button', { class: 'icon-btn', title: 'デバイスから削除', 'aria-label': 'デバイスから削除', disabled: !live(),
      onclick: (e) => arm(e.currentTarget, async () => {
        if (tracks) for (const id of ids) await api('DELETE', `/tracks/${id}`);
        else await api('POST', '/albums/delete', { ids });
        S.sel.clear(); syncState();
      }) }, ic('trash')),
    tipBtn('x', '選択を解除', () => { S.sel.clear(); renderMain(true); renderActionBar(); }));
}

/* Where can this go? The other connected DAPs; only mounted ones accept (§12). */
function transferMenu(anchor, what) {
  popover(anchor, (pop) => {
    const others = connected().filter((d) => d.id !== S.dev);
    if (!others.length) { pop.append(h('div', { class: 'row', style: { color: 'var(--fg-faint)' } }, h('span'), 'ほかの DAP が接続されていません')); return; }
    pop.append(others.map((d) => popRow(h('span', { class: dotCls(d), vars: { '--c': devColor(d) } }), d.nickname,
      h('span', { class: 'aux num' }, d.mounted && d.usage ? gb(d.usage.free) : '未マウント'),
      () => transferDialog(d, what), { disabled: !d.mounted })));
  }, { up: anchor.closest('.actionbar') != null, width: 260 });
}

async function doTransfer(d, what, convert) {
  await api('POST', '/transfer', { from: S.dev, to: d.id, ...what, convert });
  toast(`→ ${d.nickname}`); S.sel.clear(); renderAll(); syncState();
}

/* Two answers, two big buttons (§12). When the target keeps files as they are,
   both answers are the same, so there is nothing to ask. */
function transferDialog(d, what) {
  if (!d.default_format || d.default_format === 'keep') return doTransfer(d, what, false);
  const src = cur();
  const n = (what.albums || what.tracks || what.playlists || []).length;
  const unit = what.albums ? 'アルバム' : what.tracks ? '曲' : 'プレイリスト';
  const close = () => { dlg.remove(); document.removeEventListener('keydown', onKey, true); };
  const onKey = (e) => { if (e.key === 'Escape') { e.stopPropagation(); close(); } };
  const pick = (convert) => { close(); doTransfer(d, what, convert); };
  // Each answer in the colour of the side it keeps faith with: converting follows the target, as-is the source.
  const first = h('button', { class: 'opt', vars: { '--oc': `var(--a${d.color % 8})` }, onclick: () => pick(true) }, ic('wave'), h('span', {}, `${fmtLabel(d.default_format)} に変換`));
  const dlg = h('div', { class: 'dialog-wrap', onclick: (e) => { if (e.target === dlg) close(); } },
    h('div', { class: 'dialog', role: 'dialog', 'aria-modal': 'true', 'aria-label': '転送' },
      h('div', { class: 'route' },
        h('span', { class: dotCls(src), vars: { '--c': devColor(src) } }), h('span', {}, src?.nickname),
        ic('right'),
        h('span', { class: dotCls(d), vars: { '--c': devColor(d) } }), h('span', {}, d.nickname),
        h('span', { class: 'n num' }, `${n} ${unit}`)),
      first,
      h('button', { class: 'opt', vars: { '--oc': `var(--a${(src?.color ?? 0) % 8})` }, onclick: () => pick(false) }, ic('send'), h('span', {}, 'そのままの形式で送る'))));
  document.body.append(dlg);
  document.addEventListener('keydown', onKey, true);
  first.focus();
}

function playlistMenu(anchor, what) {
  popover(anchor, (pop) => {
    const input = h('input', { placeholder: '新しいプレイリスト', onkeydown: async (e) => {
      if (e.key !== 'Enter' || !input.value.trim()) return;
      const p = await api('POST', `/devices/${S.dev}/playlists`, { name: input.value, ...what });
      closePop(); toast(p.name); S.sel.clear(); setView(`pl:${p.id}`);
    } });
    pop.append(S.playlists.map((p) => popRow(ic('list'), p.name, h('span', { class: 'aux num' }, p.count || ''), async () => {
      await api('POST', `/playlists/${p.id}/items`, what);
      toast(p.name); S.sel.clear(); S.rev = -1; syncState();
    })), S.playlists.length ? h('div', { class: 'sep' }) : null, input);
  }, { up: anchor.closest('.actionbar') != null, width: 260 });
}

function newPlaylist(anchor) {
  popover(anchor, (pop) => {
    const input = h('input', { placeholder: '名前', onkeydown: async (e) => {
      if (e.key === 'Escape') closePop();
      if (e.key !== 'Enter' || !input.value.trim()) return;
      const p = await api('POST', `/devices/${S.dev}/playlists`, { name: input.value });
      closePop(); setView(`pl:${p.id}`);
    } });
    pop.append(input);
  }, { width: 232 });
}

/* ---------------------------------------------------------------- tray (the upload UI) */
function trayFormat(a) {
  const d = cur();
  const auto = d ? (d.convert_uploads ? fmtLabel(d.default_format) : 'そのまま') : '—';
  return a.format && a.format !== 'auto' ? fmtLabel(a.format) : auto;
}

function fmtChip(a, onpick) {
  const d = cur();
  const explicit = a.format && a.format !== 'auto';
  return h('button', { class: `fmt${explicit ? ' set' : ''}`, title: '形式',
    onclick: (e) => { e.stopPropagation(); formatMenu(e.currentTarget, a.format || 'auto', onpick,
      { auto: d ? (d.convert_uploads ? `${d.nickname}: ${fmtLabel(d.default_format)}` : `${d.nickname}: そのまま`) : 'デバイスに従う' }); } },
  explicit ? null : h('span', { class: 'from' }, '既定'), trayFormat(a));
}

function writeBtn(a, job) {
  const d = cur();
  return h('button', { class: 'btn primary', disabled: !live() || !!job, title: d ? `${d.nickname} に書き込む` : 'DAP が接続されていません',
    onclick: async () => { await api('POST', `/tray/${a.id}/commit`, { device: S.dev }); syncState(); } },
  ic('down'), d ? `${d.nickname} に書き込む` : '書き込む');
}

function renderTray(force) {
  const sig = JSON.stringify([S.trayList, S.uploads, S.dev, live(), cur()?.default_format, cur()?.convert_uploads,
    S.jobs.filter((j) => j.kind === 'write').map((j) => [j.stage_id, j.state, Math.round(j.progress * 40)])]);
  if (!force && sig === S.sigs.main && $('scroll').querySelector('.tray-page')) return;
  S.sigs.main = sig;
  const empty = !S.trayList.length && !S.uploads.length;
  // Two visible ways to pick, instead of a modifier key to remember (§18).
  const drop = h('div', { class: `drop-big${empty ? ' tall' : ''}`, onclick: (e) => { if (!e.target.closest('button')) pickFiles(); } },
    ic('upload'),
    h('div', { class: 'big' }, 'ファイルやフォルダをドロップ'),
    h('div', { class: 'acts' },
      h('button', { class: 'btn outline', onclick: () => pickFiles(false) }, ic('note'), 'ファイル'),
      h('button', { class: 'btn outline', onclick: () => pickFiles(true) }, ic('folders'), 'フォルダ')));
  const up = S.uploads.map((u) => h('div', { class: 'trow uploading' },
    h('div', { class: 'cv' }, ic('upload', 'pulse')),
    h('div', {}, h('div', { class: 't' }, u.name), h('div', { class: 'a num' }, `${u.count} · ${gb(u.bytes)}`),
      h('div', { class: 'bar' }, h('i', { style: { width: `${u.progress * 100}%` } }))),
    h('span'), h('span')));
  const rows = S.trayList.map((a) => {
    const job = S.jobs.find((j) => j.stage_id === a.id && (j.state === 'running' || j.state === 'queued'));
    return h('div', { class: 'trow', role: 'button', tabindex: '0', onclick: (e) => { if (!e.target.closest('button')) openTrayAlbum(a.id); } },
      h('div', { class: 'cv' }, coverEl(a.art)),
      h('div', { style: { minWidth: 0 } },
        h('div', { class: 't' }, a.title || '—'), h('div', { class: 'a' }, a.display_artist),
        h('div', { class: 'facts' }, h('span', { class: 'num' }, a.track_count), h('span', { class: 'sep' }, '·'), h('span', { class: 'num' }, mmss(a.duration)),
          h('span', { class: 'sep' }, '·'), h('span', { class: 'num' }, gb(a.size)), a.source === 'cd' ? h('span', { class: 'tag' }, 'CD') : null,
          h('span', { class: 'sep' }, '→'), fmtChip(a, async (v) => { await api('PATCH', `/tray/${a.id}`, { format: v }); S.rev = -1; syncState(); })),
        job ? h('div', { class: 'bar' }, h('i', { style: { width: `${job.progress * 100}%` } })) : null),
      h('button', { class: 'icon-btn danger', title: 'トレイから捨てる', 'aria-label': 'トレイから捨てる',
        onclick: (e) => arm(e.currentTarget, async () => { await api('DELETE', `/tray/${a.id}`); syncState(); }) }, ic('trash')),
      writeBtn(a, job));
  });
  page('page tray-page', drop, !cur() && S.trayList.length ? h('div', { class: 'away', style: 'margin-top:16px' }, h('span', { class: 'dot off' }), '書き込むには DAP を接続してください') : null,
    h('div', { class: 'tlist' }, up, rows));
}

/* ================================================================ device actions */
async function mount(d) { await api('POST', `/devices/${d.id}/mount`); syncState(); }
async function unmount(d) { await api('POST', `/devices/${d.id}/unmount`); toast(d.nickname); syncState(); }

/* ================================================================ upload → tray */
let dragDepth = 0;
const isFiles = (e) => [...(e.dataTransfer?.types || [])].includes('Files');
window.addEventListener('dragenter', (e) => { if (!isFiles(e)) return; dragDepth++; document.body.classList.add('dragging'); });
window.addEventListener('dragleave', (e) => { if (!isFiles(e)) return; if (--dragDepth <= 0) { dragDepth = 0; document.body.classList.remove('dragging'); } });
window.addEventListener('dragover', (e) => { if (isFiles(e)) e.preventDefault(); });
window.addEventListener('drop', async (e) => {
  if (!isFiles(e)) return;
  e.preventDefault(); dragDepth = 0; document.body.classList.remove('dragging');
  upload(await filesFromDrop(e.dataTransfer));
});
$('dropzone').append(ic('tray'));

async function filesFromDrop(dt) {
  const out = [];
  const walk = (entry, path) => new Promise((res) => {
    if (entry.isFile) entry.file((f) => { out.push([f, path + f.name]); res(); }, res);
    else if (entry.isDirectory) {
      const r = entry.createReader(); const all = [];
      const read = () => r.readEntries(async (ents) => {
        if (!ents.length) { for (const en of all) await walk(en, `${path}${entry.name}/`); res(); }
        else { all.push(...ents); read(); }
      }, res);
      read();
    } else res();
  });
  const entries = [...dt.items].map((i) => i.webkitGetAsEntry?.()).filter(Boolean);
  if (entries.length) for (const en of entries) await walk(en, '');
  else for (const f of dt.files) out.push([f, f.name]);
  return out;
}

function pickFiles(folder = false) {
  const p = $('picker');
  p.toggleAttribute('webkitdirectory', folder);
  p.onchange = () => { upload([...p.files].map((f) => [f, f.webkitRelativePath || f.name])); p.value = ''; };
  p.click();
}

/* Everything lands in the tray first: that is where it gets looked at (§11). */
function upload(files) {
  if (!files.length) return;
  const fd = new FormData();
  for (const [f, path] of files) { fd.append('files', f, f.name); fd.append('paths', path); }
  const first = files[0][1];
  const u = { name: first.includes('/') ? first.split('/')[0] : first, count: files.filter(([f]) => !f.type.startsWith('image/')).length,
    bytes: files.reduce((s, [f]) => s + f.size, 0), progress: 0 };
  S.uploads.push(u);
  if (S.view !== 'tray') setView('tray'); else renderAll();
  const xhr = new XMLHttpRequest();
  xhr.open('POST', '/api/upload');
  xhr.upload.onprogress = (e) => { if (e.lengthComputable) { u.progress = (e.loaded / e.total) * 0.95; renderTray(true); } };
  xhr.onload = async () => {
    S.uploads = S.uploads.filter((x) => x !== u);
    if (xhr.status !== 200) { toast(xhr.statusText || 'upload failed', true); renderAll(); return; }
    if (!JSON.parse(xhr.responseText).albums.length) toast('音声ファイルがありません', true);
    S.rev = -1; await syncState();
  };
  xhr.onerror = () => { S.uploads = S.uploads.filter((x) => x !== u); toast('upload failed', true); renderAll(); };
  xhr.send(fd);
}

/* ================================================================ sheet */
const sheet = $('sheet');
function openSheet(content, foot) {
  closePop();
  sheet.replaceChildren(
    tipBtn('x', '閉じる', closeSheet, 'icon-btn lg close'),
    h('div', { class: 'body' }, content), foot ? h('div', { class: 'foot' }, foot) : null);
  sheet.classList.add('open');
  $('scrim').classList.add('on');
}
function closeSheet() {
  closePop();
  sheet.classList.remove('open');
  $('scrim').classList.remove('on');
  S.sheet = null;
}
$('scrim').addEventListener('click', closeSheet);
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') {
    if (popEl) return closePop();
    if (S.sheet) { if (S.sheet.sub) { S.sheet.sub = null; renderSheetNow(); } else closeSheet(); return; }
    if (S.sel.size) { S.sel.clear(); renderMain(true); renderActionBar(); }
  }
  if (e.key === '/' && !/INPUT|TEXTAREA/.test(document.activeElement?.tagName)) {
    e.preventDefault(); document.querySelector('.search input')?.focus();
  }
});

function refreshSheet() {
  if (!S.sheet) return;
  if (S.sheet.type === 'device') refreshDeviceLive();
  if (S.sheet.type === 'album' && !S.sheet.sub && !sheet.contains(document.activeElement) && !popEl) {
    const sig = JSON.stringify([S.rev, live()]);
    if (sig !== S.sigs.albumLive) { S.sigs.albumLive = sig; reloadAlbum(); }
  }
}
function renderSheetNow() {
  const t = S.sheet?.type;
  if (t === 'album') renderAlbum();
  else if (t === 'device') renderDevice();
  else if (t === 'settings') renderSettings();
  else if (t === 'cdart') { closeSheet(); }
}

/* Inline editable text (§9). Saves on change; Enter commits, Esc reverts. */
function ed(value, placeholder, cls, save, extra = {}) {
  const el = h('input', { class: `ed ${cls}`, value: value ?? '', placeholder, spellcheck: 'false', 'aria-label': placeholder, ...extra });
  el._orig = value ?? '';
  el.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') el.blur();
    if (e.key === 'Escape') { el.value = el._orig; el.blur(); e.stopPropagation(); }
  });
  el.addEventListener('change', async () => {
    if (el.value === el._orig) return;
    try { await save(el.value); el._orig = el.value; } catch { el.value = el._orig; }
  });
  return el;
}

/* ---------------------------------------------------------------- album (on a DAP, or in the tray) */
// One editor, two back ends (§11): same look whether the album is on a DAP or waiting in the tray.
const SRC = {
  device: {
    get: (id) => api('GET', `/albums/${id}`),
    patch: (id, b) => api('PATCH', `/albums/${id}`, b),
    patchTrack: (tid, b) => api('PATCH', `/tracks/${tid}`, b).then((r) => r.album),
    delTrack: (tid) => api('DELETE', `/tracks/${tid}`),
    art: (id, fd) => api('PUT', `/albums/${id}/art`, fd),
    delArt: (id) => api('DELETE', `/albums/${id}/art`),
    trackArt: (tid, fd) => api('PUT', `/tracks/${tid}/art`, fd).then((r) => r.album),
    delTrackArt: (tid) => api('DELETE', `/tracks/${tid}/art`).then((r) => r.album),
    editable: () => live(),
  },
  tray: {
    get: (id) => api('GET', `/tray/${id}`),
    patch: (id, b) => api('PATCH', `/tray/${id}`, b),
    patchTrack: (tid, b) => api('PATCH', `/tray/tracks/${tid}`, b),
    delTrack: (tid) => api('DELETE', `/tray/tracks/${tid}`),
    art: (id, fd) => api('PUT', `/tray/${id}/art`, fd),
    delArt: (id) => api('DELETE', `/tray/${id}/art`),
    trackArt: (tid, fd) => api('PUT', `/tray/tracks/${tid}/art`, fd),
    delTrackArt: (tid) => api('DELETE', `/tray/tracks/${tid}/art`),
    editable: () => true,
  },
};

async function openAlbum(id) { S.sheet = { type: 'album', src: 'device', id }; S.album = await SRC.device.get(id); renderAlbum(); }
async function openTrack(albumId, trackId) { S.sheet = { type: 'album', src: 'device', id: albumId, sub: { track: trackId } }; S.album = await SRC.device.get(albumId); renderAlbum(); }
async function openTrayAlbum(id) { S.sheet = { type: 'album', src: 'tray', id }; S.album = await SRC.tray.get(id); renderAlbum(); }
async function reloadAlbum() {
  const { src, id } = S.sheet;
  const r = await fetch(src === 'tray' ? `/api/tray/${id}` : `/api/albums/${id}`);
  if (S.sheet?.type !== 'album' || S.sheet.id !== id) return;
  if (!r.ok) return closeSheet();
  S.album = await r.json();
  renderAlbum();
}

function albumFacts(a) {
  const dur = a.tracks.reduce((s, t) => s + t.duration, 0);
  const fmts = [...new Set(a.tracks.map(fmtTag))];
  return [h('span', { class: 'num' }, `${a.tracks.length}`), h('span', { class: 'sep' }, '·'),
    h('span', { class: 'num' }, mmss(dur)), ...fmts.slice(0, 3).map((f) => h('span', { class: 'tag' }, f))];
}

function renderAlbum() {
  const a = S.album;
  if (!a) return;
  const src = SRC[S.sheet.src];
  const isTray = S.sheet.src === 'tray';
  if (S.sheet.sub === 'art') {
    return renderArtSearch(a.display_artist || a.albumartist, a.title, async (url) => {
      const fd = new FormData(); fd.append('url', url);
      S.album = await src.art(a.id, fd); S.sheet.sub = null; renderAlbum(); syncState();
    });
  }
  if (S.sheet.sub?.track) return renderTrack();
  const ro = !src.editable();
  const set = (k) => async (v) => { S.album = await src.patch(a.id, { [k]: v }); S.sheet.id = S.album.id; renderAlbum(); syncState(); };
  const cover = h('div', { class: 'cover' }, coverEl(a.art, 'cover'),
    ro ? null : h('div', { class: 'ov' },
      tipBtn('upload', '画像を選ぶ', () => pickArt((f) => setAlbumArt(f))),
      tipBtn('globe', 'オンラインで探す', () => { S.sheet.sub = 'art'; renderAlbum(); }),
      a.art ? tipBtn('trash', '画像を外す', async () => { S.album = await src.delArt(a.id); renderAlbum(); syncState(); }) : null));
  if (!ro) dropImage(cover, (f) => setAlbumArt(f));
  const acts = isTray
    ? h('div', { class: 'album-acts' }, (() => { const b = writeBtn(a, null); b.addEventListener('click', () => closeSheet()); return b; })(),
      fmtChip(a, async (v) => { S.album = await src.patch(a.id, { format: v }); renderAlbum(); syncState(); }))
    : h('div', { class: 'album-acts' },
      h('button', { class: 'btn outline', disabled: ro, onclick: (e) => transferMenu(e.currentTarget, { albums: [a.id] }) }, ic('send'), '転送'),
      h('button', { class: 'btn outline', disabled: ro, onclick: (e) => playlistMenu(e.currentTarget, { album_ids: [a.id] }) }, ic('listPlus'), 'プレイリスト'),
      h('button', { class: 'btn outline', disabled: ro, onclick: (e) => formatMenu(e.currentTarget, '', async (spec) => {
        await api('POST', `/albums/${a.id}/convert`, { format: spec }); toast(fmtLabel(spec)); syncState();
      }, { keep: false }) }, ic('wave'), '形式'));
  openSheet(h('div', { class: ro ? 'readonly' : '' },
    h('div', { class: 'head' }, cover, h('div', { class: 'fields' },
      ed(a.title, 'タイトル', 'h1', set('title')),
      // Empty album artist: the computed label shows as the placeholder (§9).
      ed(a.albumartist, a.display_artist || 'アーティスト', 'h2', set('albumartist')),
      h('div', { class: 'row-inline' },
        ed(a.year, '年', 'sm num', set('year'), { style: 'width:7ch', inputmode: 'numeric' }),
        ed(a.genre, 'ジャンル', 'sm', set('genre'), { style: 'width:16ch' })),
      h('div', { class: 'facts' }, albumFacts(a)))),
    acts,
    h('div', { class: 'tracks', id: 'tracks' }, trackRows(a, ro))),
  [ro ? null : h('button', { class: 'icon-btn danger', title: isTray ? 'トレイから捨てる' : 'デバイスから削除', 'aria-label': isTray ? 'トレイから捨てる' : 'デバイスから削除',
    onclick: (e) => arm(e.currentTarget, async () => {
      await (isTray ? api('DELETE', `/tray/${a.id}`) : api('DELETE', `/albums/${a.id}`));
      closeSheet(); syncState();
    }) }, ic('trash')),
  h('div', { class: 'spacer' }),
  ro ? h('span', { class: 'away' }, h('span', { class: dotCls(cur()), vars: { '--c': devColor(cur()) } }), '閲覧のみ') : null]);
}

async function setAlbumArt(file) {
  const fd = new FormData(); fd.append('file', file);
  S.album = await SRC[S.sheet.src].art(S.album.id, fd);
  renderAlbum(); syncState();
}

function parseNo(v) {
  const m = String(v).trim().match(/^(?:(\d+)\s*[-.:]\s*)?(\d+)$/);
  return m ? (m[1] ? { disc: +m[1], track: +m[2] } : { track: +m[2] }) : null;
}

function trackRows(a, ro) {
  const src = SRC[S.sheet.src];
  const isTray = S.sheet.src === 'tray';
  const multi = Math.max(...a.tracks.map((t) => t.disc), 1) > 1;
  const rows = [];
  let disc = null;
  for (const t of a.tracks) {
    if (multi && t.disc !== disc) { disc = t.disc; rows.push(h('div', { class: 'disc num' }, `Disc ${disc}`)); }
    const no = multi ? `${t.disc}-${String(t.track).padStart(2, '0')}` : String(t.track).padStart(2, '0');
    const saveT = (k) => async (v) => {
      const body = k === 'no' ? parseNo(v) : { [k]: v };
      if (!body) throw new Error('bad');
      S.album = await src.patchTrack(t.id, body);
      renderAlbum(); syncState();
    };
    // Own artwork shows; inherited artwork is simply absent (the album cover already says it).
    const own = t.art && t.art !== a.art;
    const ta = h('div', { class: `ta${own ? '' : ' inherit'}`, title: '曲の画像' },
      own ? h('img', { src: artSrc(t.art), alt: '' }) : null,
      ro ? null : h('button', { class: 'x', 'aria-label': own ? '曲の画像を外す' : '曲の画像を選ぶ',
        onclick: async () => {
          if (own) { S.album = await src.delTrackArt(t.id); renderAlbum(); } else pickArt((f) => setTrackArt(t.id, f));
        } }, ic(own ? 'x' : 'upload')));
    if (!ro) dropImage(ta, (f) => setTrackArt(t.id, f));
    rows.push(h('div', { class: 'tr', 'data-id': t.id },
      ta,
      ed(no, '#', 'no num', saveT('no'), { inputmode: 'numeric' }),
      ed(t.title, 'タイトル', '', saveT('title')),
      ed(t.artist, a.albumartist || a.display_artist || 'アーティスト', 'sm', saveT('artist')),
      h('span', { class: 'dur num', title: fmtTag(t) }, mmss(t.duration)),
      h('span', { class: 'acts' },
        isTray && t.format ? h('span', { class: 'fmt set', style: 'margin-right:4px' }, fmtLabel(t.format)) : null,
        !isTray && !ro ? tipBtn('listPlus', 'プレイリストに追加', (e) => playlistMenu(e.currentTarget, { track_ids: [t.id] })) : null,
        tipBtn('right', '詳細', () => { S.sheet.sub = { track: t.id }; renderAlbum(); }),
        ro ? null : h('button', { class: 'icon-btn danger del', 'aria-label': '曲を削除', title: '曲を削除',
          onclick: (e) => arm(e.currentTarget, async () => {
            const r = await src.delTrack(t.id);
            if (r.deleted || !r.tracks) { closeSheet(); syncState(); return; }
            S.album = r; renderAlbum(); syncState();
          }) }, ic('trash')))));
  }
  return rows;
}

async function setTrackArt(tid, file) {
  const fd = new FormData(); fd.append('file', file);
  S.album = await SRC[S.sheet.src].trackArt(tid, fd);
  if (S.sheet.sub?.track) renderTrack(); else renderAlbum();
  syncState();
}

/* ---------------------------------------------------------------- track detail */
async function renderTrack() {
  const a = S.album;
  const isTray = S.sheet.src === 'tray';
  const src = SRC[S.sheet.src];
  const tid = S.sheet.sub.track;
  const i = a.tracks.findIndex((t) => t.id === tid);
  if (i < 0) { S.sheet.sub = null; return renderAlbum(); }
  const t = isTray ? { ...a.tracks[i], album: a.title, albumartist: a.albumartist, album_art: a.art } : await api('GET', `/tracks/${tid}`);
  if (S.sheet?.sub?.track !== tid) return;
  const ro = !src.editable();
  const go = (j) => { S.sheet.sub = { track: a.tracks[j].id }; renderTrack(); };
  const save = (k) => async (v) => {
    const body = k === 'disc' || k === 'track' ? { [k]: +v || 0 } : { [k]: v };
    const r = await src.patchTrack(tid, body);
    S.album = r; S.sheet.id = r.id;
    if (!isTray && !r.tracks.some((x) => x.id === tid)) {
      // The track moved to another album: follow it there.
      const nt = await api('GET', `/tracks/${tid}`); S.sheet.id = nt.album_id; S.album = await SRC.device.get(nt.album_id);
    }
    renderTrack(); syncState();
  };
  const own = t.art && t.art !== t.album_art;
  const art = own ? t.art : t.album_art;
  const cover = h('div', { class: 'cover' }, coverEl(art, 'cover'),
    ro ? null : h('div', { class: 'ov' },
      tipBtn('upload', '曲の画像を選ぶ', () => pickArt((f) => setTrackArt(tid, f))),
      own ? tipBtn('x', 'アルバムの画像に戻す', async () => { S.album = await src.delTrackArt(tid); renderTrack(); }) : null));
  if (!ro) dropImage(cover, (f) => setTrackArt(tid, f));
  const kv = (k, v) => [h('div', { class: 'k' }, k), h('div', { class: 'v' }, v)];
  const fixed = (v) => h('div', { class: 'ed', style: 'pointer-events:none' }, v);
  const fileInfo = [fmtTag(t), t.channels ? `${t.channels}ch` : '', t.bitrate ? `${Math.round(t.bitrate / 1000)} kbps` : '', t.size ? gb(t.size) : ''].filter(Boolean).join(' · ');
  const fmtCtl = isTray
    ? h('button', { class: `fmt${t.format ? ' set' : ''}`, style: 'margin-left:8px', onclick: (e) => formatMenu(e.currentTarget, t.format || 'auto', async (v) => {
      S.album = await src.patchTrack(tid, { format: v === 'auto' ? '' : v }); renderTrack();
    }, { auto: `アルバムに従う（${trayFormat(a)}）` }) }, t.format ? fmtLabel(t.format) : h('span', { class: 'from' }, 'アルバムに従う'), ic('updown'))
    : ro ? null : h('button', { class: 'fmt', style: 'margin-left:8px', onclick: (e) => formatMenu(e.currentTarget, '', async (spec) => {
      await api('POST', `/tracks/${tid}/convert`, { format: spec }); toast(fmtLabel(spec)); syncState();
    }, { keep: false }) }, '変える', ic('updown'));
  openSheet(h('div', { class: ro ? 'readonly' : '' },
    h('div', { class: 'td-nav' },
      tipBtn('left', 'アルバムへ戻る', () => { S.sheet.sub = null; renderAlbum(); }),
      h('span', { class: 'spacer' }),
      tipBtn('up', '前の曲', () => go(i - 1), 'icon-btn', { disabled: i === 0 }),
      h('span', { class: 'num' }, `${i + 1}/${a.tracks.length}`),
      tipBtn('up', '次の曲', () => go(i + 1), 'icon-btn', { disabled: i === a.tracks.length - 1, style: 'transform:rotate(180deg)' }),
      h('span', { style: 'width:40px' })),
    h('div', { class: 'head td-head' }, cover, h('div', { class: 'fields' },
      ed(t.title, 'タイトル', 'h1', save('title')),
      ed(t.artist, t.albumartist || a.display_artist || 'アーティスト', 'h2', save('artist')),
    )),
    h('div', { class: 'kv' },
      kv('アルバム', isTray ? fixed(t.album) : ed(t.album, 'アルバム', '', save('album'))),
      kv('アルバムアーティスト', isTray ? fixed(t.albumartist || a.display_artist) : ed(t.albumartist, a.display_artist || 'アルバムアーティスト', '', save('albumartist'))),
      kv('作曲者', ed(t.composer, '—', '', save('composer'))),
      kv('ディスク', ed(String(t.disc), '1', 'num', save('disc'), { inputmode: 'numeric', style: 'width:8ch' })),
      kv('トラック', ed(String(t.track), '#', 'num', save('track'), { inputmode: 'numeric', style: 'width:8ch' })),
      h('div', { class: 'k', style: 'margin-top:20px' }, '形式'),
      h('div', { class: 'v', style: 'margin-top:20px;display:flex;align-items:center;flex-wrap:wrap;gap:4px' }, h('span', { class: 'stat' }, fileInfo), fmtCtl),
      kv('ファイル', h('div', { class: 'v mono' }, isTray ? t.name : t.path)),
      !isTray && t.playlists?.length ? kv('プレイリスト', h('div', { class: 'chips' }, t.playlists.map((p) =>
        h('button', { class: 'chip', onclick: () => { closeSheet(); setView(`pl:${p.id}`); } }, ic('list'), p.name)))) : null)),
  ro ? null : [
    h('button', { class: 'icon-btn danger', title: '曲を削除', 'aria-label': '曲を削除',
      onclick: (e) => arm(e.currentTarget, async () => {
        const r = await src.delTrack(tid);
        if (r.deleted || !r.tracks) { closeSheet(); syncState(); return; }
        S.album = r; S.sheet.sub = null; renderAlbum(); syncState();
      }) }, ic('trash')),
    h('div', { class: 'spacer' }),
    isTray ? null : h('button', { class: 'btn outline', onclick: (e) => playlistMenu(e.currentTarget, { track_ids: [tid] }) }, ic('listPlus'), 'プレイリスト'),
  ]);
}

function pickArt(cb) {
  const p = $('artpicker');
  p.onchange = () => { if (p.files[0]) cb(p.files[0]); p.value = ''; };
  p.click();
}

function dropImage(el, cb) {
  el.addEventListener('dragover', (e) => { if (isFiles(e)) { e.preventDefault(); e.stopPropagation(); el.classList.add('drop'); } });
  el.addEventListener('dragleave', () => el.classList.remove('drop'));
  el.addEventListener('drop', (e) => {
    el.classList.remove('drop');
    const f = [...e.dataTransfer.files].find((x) => x.type.startsWith('image/'));
    if (!f) return;
    e.preventDefault(); e.stopPropagation(); dragDepth = 0; document.body.classList.remove('dragging');
    cb(f);
  });
}

// Paste an image while an album is open → it becomes the cover.
document.addEventListener('paste', (e) => {
  if (S.sheet?.type !== 'album' || S.sheet.sub || /INPUT/.test(document.activeElement?.tagName) || !SRC[S.sheet.src].editable()) return;
  const f = [...(e.clipboardData?.files || [])].find((x) => x.type.startsWith('image/'));
  if (f) { e.preventDefault(); setAlbumArt(f); }
});

/* ---------------------------------------------------------------- artwork search */
function renderArtSearch(artist, album, onPick, onBack) {
  const grid = h('div', { class: 'artgrid' });
  const qa = h('input', { type: 'search', value: artist || '', placeholder: 'アーティスト' });
  const qb = h('input', { type: 'search', value: album || '', placeholder: 'タイトル' });
  const run = async () => {
    grid.replaceChildren(Array.from({ length: 6 }, () => h('div', {}, h('div', { class: 'cv pulse' }))));
    const res = await api('GET', `/art/search?artist=${encodeURIComponent(qa.value)}&album=${encodeURIComponent(qb.value)}`);
    if (!res.length) {
      grid.replaceChildren(h('div', { class: 'sub', style: { gridColumn: '1/-1' } }, S.settings?.online === false ? 'オンライン検索はオフです' : '—'));
      return;
    }
    grid.replaceChildren(res.map((r) => {
      const img = h('img', { src: r.thumb, alt: '', loading: 'lazy' });
      const b = h('button', { onclick: () => onPick(r.full) },
        h('div', { class: 'cv' }, img, h('span', { class: 'src' }, h('span', { class: 'tag' }, r.source === 'caa' ? 'MB' : 'iT'))),
        h('div', { class: 't' }, r.title), h('div', { class: 'a' }, [r.artist, r.year].filter(Boolean).join(' · ')));
      img.addEventListener('error', () => b.remove());
      return b;
    }));
  };
  [qa, qb].forEach((i) => i.addEventListener('keydown', (e) => e.key === 'Enter' && run()));
  openSheet(h('div', { class: 'artsearch' },
    tipBtn('left', '戻る', onBack || (() => { S.sheet.sub = null; renderSheetNow(); })),
    h('div', { class: 'q' }, h('label', { class: 'search' }, ic('search'), qa), h('label', { class: 'search' }, ic('search'), qb)),
    grid));
  run();
}

/* ---------------------------------------------------------------- shared controls */
function switchEl(on, onchange) {
  return h('button', { class: 'switch', role: 'switch', 'aria-checked': String(!!on),
    onclick: (e) => { const v = e.currentTarget.getAttribute('aria-checked') !== 'true'; e.currentTarget.setAttribute('aria-checked', String(v)); onchange(v); } },
  h('span', { class: 'tr2' }));
}
function seg(options, value, onpick, cls = '') {
  const el = h('div', { class: `seg ${cls}`, role: 'radiogroup' }, options.map(([v, label, title]) =>
    h('button', { 'aria-pressed': String(v === value), title: title || '', 'aria-label': title || String(v), 'data-v': String(v),
      onclick: (e) => {
        el.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', 'false'));
        e.currentTarget.setAttribute('aria-pressed', 'true');
        onpick(v);
      } }, label)));
  return el;
}
const gh = (txt) => h('div', { class: 'gh' }, txt);
const line = (label, hint, ctl) => h('div', { class: 'line' }, h('div', { class: 'l' }, label, hint ? h('small', {}, hint) : null), ctl);

/* ---------------------------------------------------------------- device settings */
function openDevice(id, focusName = false) { S.sheet = { type: 'device', id, focusName }; renderDevice(); }

function renderDevice() {
  const d = devById(S.sheet.id);
  if (!d) return closeSheet();
  const c = devColor(d);
  const patch = async (body) => { await api('PATCH', `/devices/${d.id}`, body); await syncState(); };
  const name = ed(d.nickname, d.model || 'DAP', 'h1', (v) => patch({ nickname: v }));
  openSheet(h('div', { class: 'settings' },
    h('div', { class: 'grp' },
      h('div', { class: 'dhead', vars: { '--c': c } },
        h('span', { class: `big ${dotCls(d)}`, id: 'ddot', vars: { '--c': c } }),
        h('div', {}, name, h('div', { class: 'sub' }, [d.vendor, d.model].filter(Boolean).join(' '), h('span', { class: 'faint num', id: 'dsub' }, deviceSub(d))))),
      h('div', { class: 'section', id: 'dcap', vars: { '--c': c } }, capacity(d)),
      h('div', { class: 'section swatches' }, Array.from({ length: 8 }, (_, i) =>
        h('button', { class: 'sw', vars: { '--c': `var(--d${i})` }, 'aria-pressed': String(d.color === i), 'aria-label': `色 ${i + 1}`,
          onclick: async () => { await patch({ color: i }); renderDevice(); } })))),
    formatSection(d, async (k, v) => { await patch({ [k]: v }); renderDevice(); }),
    pathSection(d, (k, v) => patch({ [k]: v }), d.id),
    playlistSection(d, async (k, v) => { await patch({ [k]: v }); renderDevice(); }, d.id),
    h('div', { class: 'grp' }, gh('接続'),
      line('接続したら自動でマウント', null, switchEl(d.automount, (v) => patch({ automount: v }))),
      line('中身を読み直す', h('span', { class: 'num', id: 'dscan' }, scanInfo(d)),
        h('button', { class: 'btn outline', disabled: !d.mounted, onclick: async () => { await api('POST', `/devices/${d.id}/scan`); syncState(); } }, ic('sync'), '読み直す'))),
  ), [
    h('button', { class: 'icon-btn danger', title: '登録を解除', 'aria-label': '登録を解除',
      onclick: (e) => arm(e.currentTarget, async () => { await api('DELETE', `/devices/${d.id}`); closeSheet(); S.dev = null; S.rev = -1; syncState(); }) }, ic('trash')),
    h('div', { class: 'spacer' }),
    h('span', { id: 'dmount' }, mountButton(d)),
  ]);
  if (S.sheet.focusName) { name.focus(); name.select(); S.sheet.focusName = false; }
}

function scanInfo(d) { return `${num(d.album_count)} アルバム · ${num(d.track_count)} 曲${d.scanned_at ? ` · ${ago(d.scanned_at)}` : ''}`; }
function deviceSub(d) { return d.connected ? `  ${d.fstype}${d.label ? ` · ${d.label}` : ''}` : `  ${ago(d.last_seen)}`; }
function capacity(d) {
  const u = d.usage;
  if (!u) return h('div', { class: 'capbar' });
  return [h('div', { class: 'capbar' }, h('i', { style: { width: `${(u.used / u.total) * 100}%` } })),
    h('div', { class: 'caprow num' }, h('span', {}, `${gb(u.used)} · ${num(d.track_count)} 曲`), h('span', {}, `空き ${gb(u.free)}`))];
}
function mountButton(d) {
  if (!d.connected) return null;
  return d.mounted
    ? h('button', { class: 'btn outline', onclick: () => unmount(d) }, ic('eject'), '取り外す')
    : h('button', { class: 'btn primary', onclick: () => mount(d) }, ic('plug'), 'マウント');
}
function refreshDeviceLive() {
  const d = devById(S.sheet.id);
  if (!d) return closeSheet();
  const sig = JSON.stringify([d.mounted, d.connected, d.usage, d.album_count, d.track_count, d.scanned_at]);
  if (sig === S.sigs.devLive) return;
  S.sigs.devLive = sig;
  const dot = $('ddot');
  if (dot) dot.className = `big ${dotCls(d)}`;
  if ($('dsub')) $('dsub').textContent = deviceSub(d);
  if ($('dscan')) $('dscan').textContent = scanInfo(d);
  $('dcap')?.replaceChildren(capacity(d));
  $('dmount')?.replaceChildren(mountButton(d));
}

/* ---------------------------------------------------------------- app settings */
async function openSettings() { S.sheet = { type: 'settings' }; S.settings = await api('GET', '/settings'); renderSettings(); }

function applyTheme(t) {
  if (t === 'light' || t === 'dark') document.documentElement.dataset.theme = t;
  else delete document.documentElement.dataset.theme;
}

function renderSettings() {
  const s = S.settings;
  const set = async (k, v) => { S.settings = await api('PATCH', '/settings', { [k]: v }); if (k === 'theme') applyTheme(v); if (k === 'compilation_label') { S.rev = -1; syncState(); } };
  const lvl = h('span', { class: 'num' }, s.flac_level);
  openSheet(h('div', { class: 'settings' },
    h('div', { class: 'grp' }, h('div', { class: 'ed h1', style: 'pointer-events:none' }, '設定')),
    h('div', { class: 'grp' }, gh('表示'),
      line('テーマ', null, seg([['auto', ic('auto'), 'システムに合わせる'], ['light', ic('sun'), 'ライト'], ['dark', ic('moon'), 'ダーク']], s.theme, (v) => set('theme', v))),
      line('アルバムアーティストがないアルバム', null,
        seg([['various', 'Various Artists'], ['names', 'A、B、他N名']], s.compilation_label, (v) => set('compilation_label', v)))),
    h('div', { class: 'grp' }, gh('オンライン'),
      line('曲名とジャケットをオンラインで探す', 'MusicBrainz · Cover Art Archive · iTunes', switchEl(s.online, (v) => set('online', v))),
      h('div', { style: 'margin-top:10px' },
        h('div', { style: 'font-size:13px;color:var(--fg-muted);margin-bottom:6px' }, 'MusicBrainz に伝える連絡先'),
        h('input', { class: 'field', value: s.mb_contact, placeholder: 'mail@example.com', spellcheck: 'false', onchange: (e) => set('mb_contact', e.target.value) }))),
    h('div', { class: 'grp' }, gh('CD'),
      line('FLAC 圧縮レベル', '大きいほどファイルが小さく、取り込みが遅くなります。音は同じです',
        h('div', { class: 'range' }, h('input', { type: 'range', min: 0, max: 8, value: s.flac_level,
          oninput: (e) => (lvl.textContent = e.target.value), onchange: (e) => set('flac_level', +e.target.value) }), lvl)),
      line('取り込みが終わったら取り出す', null, switchEl(s.cd_eject, (v) => set('cd_eject', v)))),
    h('div', { class: 'grp' }, gh('新しく登録するデバイスの初期値'),
      h('div', { class: 'path' }, h('span', { class: 'slash' }, '/'),
        h('input', { class: 'root', value: s.default_root, spellcheck: 'false', onchange: (e) => set('default_root', e.target.value) }),
        h('span', { class: 'slash' }, '/'),
        h('input', { class: 'tpl', value: s.default_template, spellcheck: 'false', onchange: (e) => set('default_template', e.target.value) })),
      h('div', { class: 'path', style: 'margin-top:8px' }, h('span', { class: 'slash' }, '/'),
        h('input', { class: 'tpl', value: s.default_playlist_dir, spellcheck: 'false', onchange: (e) => set('default_playlist_dir', e.target.value) }),
        h('span', { class: 'slash', style: 'padding-right:8px' }, '/*.m3u8'))),
    h('div', { class: 'grp' }, gh('このサーバー'),
      h('div', { class: 'stat' },
        h('div', {}, 'データ    ', h('b', {}, s._info.data_dir)),
        h('div', {}, 'トレイ    ', h('b', {}, gb(s._info.tray_bytes))),
        h('div', {}, '空き容量  ', h('b', {}, gb(s._info.free))),
        h('div', {}, 'バージョン ', h('b', {}, s._info.version)))),
  ));
}

/* ---------------------------------------------------------------- CD page */
function cdState() {
  const cd = S.cd;
  if (!S.cdEdit || S.cdEdit.discid !== cd.discid) {
    S.cdEdit = { discid: cd.discid, rel: 0, over: {}, tracks: {}, looked: cd.releases != null };
  }
  return S.cdEdit;
}

function cdMeta() {
  const e = cdState(); const r = S.cd.releases?.[e.rel] || {};
  const v = (k) => (k in e.over ? e.over[k] : r[k] || '');
  return {
    title: v('title'), artist: v('artist'), year: v('year'), genre: v('genre'),
    disc: r.disc || 1, release_id: r.release_id || '', art_url: 'art_url' in e.over ? e.over.art_url : r.art_full || '',
    art_preview: 'art_url' in e.over ? e.over.art_url : r.art || '',
    tracks: (S.cd.tracks || []).map((t, i) => ({
      title: e.tracks[i]?.title ?? r.tracks?.[i]?.title ?? '',
      artist: e.tracks[i]?.artist ?? r.tracks?.[i]?.artist ?? '',
      duration: t.duration,
    })),
  };
}

/* No disc / tray open / ripping / ready: each state gets its own page (§16). */
function renderCDPage(force) {
  const cd = S.cd;
  const job = cdJob();
  const e = cd.state === 'disc' ? cdState() : null;
  const looked = cd.releases != null;
  if (e && looked && !e.looked) { e.looked = true; if (!Object.keys(e.over).length) force = true; }
  const sig = JSON.stringify([cd.state, cd.discid, looked, e?.rel, !!job]);
  const scroll = $('scroll');
  if (!force && sig === S.sigs.main && scroll.querySelector('.cdpage, .state')) {
    // Same page: only the moving parts change.
    if (job) {
      $('cdgo')?.replaceChildren(ripButton());
      scroll.querySelectorAll('#cdtracks .tr').forEach((row) => {
        const i = +row.dataset.i;
        row.classList.toggle('cur', job.track === i);
        row.classList.toggle('done', job.track > i);
      });
    }
    return;
  }
  if (scroll.contains(document.activeElement) && document.activeElement.tagName === 'INPUT' && !force) return;
  S.sigs.main = sig;
  if (cd.state !== 'disc') {
    const open = cd.state === 'open';
    const bad = cd.state === 'unreadable';
    // An error is the one place a sentence earns its keep: what happened, and what to try (§18).
    const why = !bad ? null : cd.reason === 'data'
      ? [h('h2', {}, '音楽トラックがありません'), h('p', {}, 'データ CD か DVD のようです。音楽 CD を入れてください。')]
      : [h('h2', {}, 'ディスクを読めませんでした'), h('p', {}, '傷や汚れ、またはドライブの不調かもしれません。取り出して、盤面を拭いてから入れ直してください。')];
    page('state',
      h('div', { class: 'mark' }, ic(bad ? 'alert' : 'disc')),
      why || h('h2', {}, open ? 'トレイが開いています' : 'ディスクが入っていません'),
      bad && cd.detail ? h('span', { class: 'tag' }, cd.detail) : null,
      h('div', { class: 'acts' },
        open ? h('button', { class: 'btn outline', onclick: () => api('POST', '/cd/close').then(syncState) }, ic('up'), '閉じる')
          : h('button', { class: 'btn outline', onclick: () => api('POST', '/cd/eject').then(syncState) }, ic('eject'), '開ける')));
    return;
  }
  const m = cdMeta();
  const rels = cd.releases;
  const set = (k) => async (v) => { e.over[k] = v; renderSide(true); };
  const cover = h('div', { class: 'cover' },
    m.art_preview ? h('img', { src: m.art_preview, alt: '' }) : h('div', { class: 'placeholder-art' }, ic('disc', rels == null ? 'spin' : '')),
    h('div', { class: 'ov' }, tipBtn('globe', 'オンラインで探す', () => {
      S.sheet = { type: 'cdart' };
      renderArtSearch(m.artist, m.title, (url) => { e.over.art_url = url; closeSheet(); renderCDPage(true); }, closeSheet);
    })));
  const relNav = rels && rels.length > 1 ? h('div', { class: 'rel' },
    tipBtn('left', '前の候補', () => { e.rel = (e.rel + rels.length - 1) % rels.length; e.over = {}; e.tracks = {}; renderCDPage(true); }),
    h('span', { class: 'num' }, `${e.rel + 1}/${rels.length}`),
    tipBtn('right', '次の候補', () => { e.rel = (e.rel + 1) % rels.length; e.over = {}; e.tracks = {}; renderCDPage(true); }),
    h('span', { class: 'tag', style: { marginLeft: '6px' } }, [rels[e.rel].country, rels[e.rel].discs > 1 ? `${rels[e.rel].disc}/${rels[e.rel].discs}` : ''].filter(Boolean).join(' ') || '—')) : null;
  const head = h('div', { class: 'phead head', inert: job ? true : null }, cover, h('div', { class: 'fields' },
    relNav,
    rels == null ? h('div', { class: 'away' }, ic('sync', 'spin'), '曲名を探しています') : null,
    ed(m.title, 'タイトル', 'h1', set('title')),
    ed(m.artist, 'アーティスト', 'h2', async (v) => { e.over.artist = v; document.querySelectorAll('#cdtracks .ed.sm').forEach((i) => (i.placeholder = v || 'アーティスト')); }),
    h('div', { class: 'row-inline' },
      ed(m.year, '年', 'sm num', set('year'), { style: 'width:7ch' }),
      ed(m.genre, 'ジャンル', 'sm', set('genre'), { style: 'width:16ch' })),
    h('div', { class: 'facts' }, h('span', { class: 'num' }, `${m.tracks.length}`), h('span', { class: 'sep' }, '·'),
      h('span', { class: 'num' }, mmss(m.tracks.reduce((s, t) => s + t.duration, 0))), h('span', { class: 'tag' }, 'FLAC 16/44.1'))));
  const tracks = h('div', { class: 'tracks', id: 'cdtracks', inert: job ? true : null }, m.tracks.map((t, i) => h('div', { class: `tr${job && job.track === i ? ' cur' : ''}${job && job.track > i ? ' done' : ''}`, 'data-i': i },
    h('span'),
    h('span', { class: 'no num', style: { padding: '2px 4px' } }, String(i + 1).padStart(2, '0')),
    ed(t.title, `Track ${i + 1}`, '', async (v) => { (e.tracks[i] ||= {}).title = v; }),
    ed(t.artist, m.artist || 'アーティスト', 'sm', async (v) => { (e.tracks[i] ||= {}).artist = v; }),
    h('span', { class: 'dur num' }, mmss(t.duration)), h('span'))));
  page('page cdpage', head, tracks,
    h('div', { class: 'bottom' },
      tipBtn('eject', '取り出す', () => api('POST', '/cd/eject').then(syncState), 'icon-btn lg', { disabled: !!job }),
      h('div', { style: { flex: 1 }, id: 'cdgo' }, ripButton())));
}

function ripButton() {
  const job = cdJob();
  const m = S.cd.tracks ? cdMeta() : null;
  if (job) {
    return h('button', { class: 'btn block progress', vars: { '--p': `${job.progress * 100}%` } },
      ic('disc', 'spin'), h('span', { class: 'num' }, job.detail || ''), h('span', { class: 'aux num' }, `${Math.round(job.progress * 100)}%`));
  }
  return h('button', { class: 'btn primary block', disabled: !m, onclick: rip },
    ic('toTray'), h('span', {}, 'トレイに送る'), m ? h('span', { class: 'aux num' }, mmss(m.tracks.reduce((s, t) => s + t.duration, 0))) : null);
}

async function rip() {
  document.activeElement?.blur?.();
  await new Promise((r) => setTimeout(r, 30));
  const meta = cdMeta();
  await api('POST', '/cd/rip', { meta: { ...meta, tracks: meta.tracks.map(({ title, artist }) => ({ title, artist })) } });
  syncState();
}

/* ================================================================ boot */
(async function boot() {
  try {
    [S.settings, S.formats] = await Promise.all([api('GET', '/settings'), api('GET', '/formats')]);
    applyTheme(S.settings.theme);
  } catch {}
  if (!isLib() && !['tray', 'cd'].includes(S.view)) S.view = 'albums';
  poll();
})();
