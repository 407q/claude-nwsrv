// DapDock web UI. No build step: plain ES modules, DOM built with h().
// Design rules live in docs/DESIGN.md; comments here point at them as §n.

/* ================================================================ icons */
// 24px grid, 1.75 stroke (§5). Drawn for this app; each glyph is one idea.
const ICONS = {
  plus: '<path d="M12 5v14M5 12h14"/>',
  x: '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  eject: '<path d="M12 5l7 8H5z"/><path d="M5 18h14"/>',
  plug: '<path d="M9 3v5M15 3v5"/><path d="M7 8h10v3a5 5 0 0 1-10 0z"/><path d="M12 16v5"/>',
  sliders: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
  disc: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.5"/>',
  library: '<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/><rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2"/>',
  image: '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="M20.5 16l-5-5-9 8.5"/>',
  upload: '<path d="M12 15V4.5M7.5 9L12 4.5 16.5 9"/><path d="M5 19.5h14"/>',
  down: '<path d="M12 4.5V15M7.5 10.5L12 15l4.5-4.5"/><path d="M5 19.5h14"/>',
  trash: '<path d="M4.5 7h15M10 11v6M14 11v6"/><path d="M6.5 7l1 12.5h9l1-12.5M9.5 7V4.5h5V7"/>',
  sync: '<path d="M19.5 12a7.5 7.5 0 0 1-13 5.1M4.5 12a7.5 7.5 0 0 1 13-5.1"/><path d="M17.5 3.5v3.5H14M6.5 20.5V17H10"/>',
  left: '<path d="M14.5 6l-6 6 6 6"/>',
  right: '<path d="M9.5 6l6 6-6 6"/>',
  globe: '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c2.5 2.6 3.5 5.4 3.5 8.5s-1 5.9-3.5 8.5c-2.5-2.6-3.5-5.4-3.5-8.5s1-5.9 3.5-8.5z"/>',
  alert: '<path d="M12 4l9 16H3z"/><path d="M12 10v4.5M12 17.2v.1"/>',
  music: '<path d="M9 18V6l10-2v12"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="16.5" cy="16" r="2.5"/>',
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
  for (const c of kids.flat(Infinity)) {
    if (c == null || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}
const $ = (id) => document.getElementById(id);
const tipBtn = (icon, title, onclick, cls = 'icon-btn') =>
  h('button', { class: cls, title, 'aria-label': title, onclick }, ic(icon));

/* ================================================================ format */
const mmss = (s) => { s = Math.round(s || 0); const h_ = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, x = s % 60;
  return (h_ ? `${h_}:${String(m).padStart(2, '0')}` : `${m}`) + `:${String(x).padStart(2, '0')}`; };
const gb = (b) => b >= 1e12 ? `${(b / 1e12).toFixed(2)} TB` : `${(b / 1e9).toFixed(b < 1e10 ? 2 : 1)} GB`;
const ago = (t) => { if (!t) return ''; const d = Date.now() / 1000 - t;
  if (d < 90) return 'たった今'; if (d < 3600) return `${Math.round(d / 60)}分前`;
  if (d < 86400) return `${Math.round(d / 3600)}時間前`; return `${Math.round(d / 86400)}日前`; };
const devColor = (d) => `var(--d${(d?.color ?? 0) % 8})`;
const fold = (s) => (s || '').normalize('NFKC').toLowerCase();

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

/* ================================================================ state */
const S = {
  devices: [], jobs: [], cd: { state: 'none' }, rev: null, albums: [],
  view: localStorage.getItem('view') || 'library',
  q: '', sheet: null, album: null, fresh: new Set(), dropTarget: null,
  cdEdit: null, sigs: {},
};
const registered = () => S.devices.filter((d) => d.registered);
const devById = (id) => S.devices.find((d) => d.id === id);
const jobFor = (albumId, devId) => S.jobs.find((j) => (j.state === 'running' || j.state === 'queued')
  && j.album_id === albumId && j.device_id === devId);
const cdJob = () => S.jobs.find((j) => j.lane === 'cd' && (j.state === 'running' || j.state === 'queued'));

async function poll() {
  try {
    const st = await fetch('/api/state').then((r) => r.json());
    const prevCdJob = cdJob();
    Object.assign(S, { devices: st.devices, jobs: st.jobs, cd: st.cd });
    if (S.view !== 'library' && S.view !== 'cd' && !devById(S.view)) setView('library');
    if (S.view === 'cd' && !S.cd.drive) setView('library');
    if (st.rev !== S.rev) { S.rev = st.rev; await loadAlbums(); }
    renderSide(); renderTop(); renderGrid(); refreshSheet();
    // A rip that just finished: show the album it produced.
    if (prevCdJob && !cdJob() && S.sheet?.type === 'cd') {
      const done = S.jobs.find((j) => j.id === prevCdJob.id);
      if (done?.album_id && done.state === 'done') openAlbum(done.album_id);
    }
  } catch (e) { /* server restarting: keep the last picture */ }
  setTimeout(poll, document.hidden ? 4000 : 1200);
}

async function loadAlbums() {
  S.albums = await fetch('/api/albums').then((r) => r.json());
}

function setView(v) {
  S.view = v;
  try { localStorage.setItem('view', v); } catch {}
  renderSide(); renderTop(); renderGrid();
  if (v === 'cd') openCD();
}

/* ================================================================ sidebar */
function deviceItem(d) {
  const c = devColor(d);
  // Shape encodes state, colour encodes identity (§2).
  const dotCls = !d.registered ? 'dot new' : !d.connected ? 'dot off' : d.mounted ? 'dot' : 'dot ring';
  const cls = ['item', !d.connected && 'offline', !d.registered && 'candidate',
    d.id && S.dropTarget === d.id && 'drop'].filter(Boolean).join(' ');
  const usage = d.usage;
  const name = d.registered ? d.nickname || d.model || 'DAP' : [d.vendor, d.model].filter(Boolean).join(' ') || d.label || 'USB';
  const trail = h('span', { class: 'trail' },
    d.registered && d.connected && (d.mounted
      ? tipBtn('eject', '取り外す', (e) => { e.stopPropagation(); unmount(d); })
      : tipBtn('plug', 'マウント', (e) => { e.stopPropagation(); mount(d); })),
    d.registered && tipBtn('sliders', '設定', (e) => { e.stopPropagation(); openDevice(d.id); }),
    !d.registered && h('span', { class: 'icon-btn' }, ic('plus')));
  const el = h('button', {
    class: cls, 'aria-current': S.view === d.id ? 'true' : 'false', vars: { '--c': c },
    title: d.registered ? '' : '登録',
    onclick: () => d.registered ? setView(d.id) : registerDevice(d),
  }, h('span', { class: dotCls }), h('span', { class: 'name' }, name), trail);
  if (d.registered) {
    el.addEventListener('dragover', (e) => {
      if (!d.mounted) return;
      e.preventDefault();
      if (S.dropTarget !== d.id) { S.dropTarget = d.id; renderSide(true); }
    });
    el.addEventListener('dragleave', () => { if (S.dropTarget === d.id) { S.dropTarget = null; renderSide(true); } });
    el.addEventListener('drop', (e) => {
      e.preventDefault(); e.stopPropagation(); S.dropTarget = null; document.body.classList.remove('dragging');
      dragDepth = 0;
      const albumId = e.dataTransfer.getData('application/x-album');
      if (albumId) place(albumId, d.id);
      else filesFromDrop(e.dataTransfer).then((f) => upload(f, d.id));
      renderSide(true);
    });
  }
  const wrap = h('div', { style: { color: c } }, el);
  if (usage && usage.total) {
    const pct = Math.min(100, (usage.used / usage.total) * 100);
    // Capacity is shown at the scale it matters: a hairline that turns red near full.
    wrap.append(h('div', { class: 'cap', style: { margin: '-4px 8px 6px 38px', color: pct > 95 ? 'var(--danger)' : c } },
      h('i', { style: { width: `${pct}%` } })));
  }
  return wrap;
}

function renderSide(force = false) {
  const sig = JSON.stringify([S.devices.map((d) => [d.id, d.key, d.nickname, d.color, d.mounted, d.connected,
    d.usage && Math.round(d.usage.used / 1e8)]), S.jobs.map((j) => [j.id, j.state, Math.round(j.progress * 50)]),
    S.cd.state, S.cd.drive, S.view, S.dropTarget, S.albums.length]);
  if (!force && sig === S.sigs.side) return;
  S.sigs.side = sig;
  const devs = S.devices;
  const reg = devs.filter((d) => d.registered);
  const cand = devs.filter((d) => !d.registered).sort((a, b) => b.likely_dap - a.likely_dap);
  const side = $('side');
  side.replaceChildren(
    h('nav', { class: 'nav' },
      h('button', { class: 'item', 'aria-current': S.view === 'library' ? 'true' : 'false', onclick: () => setView('library') },
        ic('library'), h('span', { class: 'name' }, 'ライブラリ'), h('span', { class: 'count num' }, S.albums.length || ''))),
    reg.length || cand.length ? h('nav', { class: 'nav' }, reg.map(deviceItem), cand.map(deviceItem)) : null,
    S.cd.drive ? h('nav', { class: 'nav' },
      h('button', { class: `item${S.cd.state === 'disc' ? '' : ' offline'}`, 'aria-current': S.view === 'cd' ? 'true' : 'false',
        onclick: () => setView('cd') },
        ic('disc', cdJob() ? 'spin' : ''),
        h('span', { class: 'name' }, S.cd.state === 'disc' ? (cdTitle() || 'CD') : 'CD'),
        h('span', { class: 'count num' }, S.cd.tracks ? S.cd.tracks.length : ''))) : null,
    h('div', { class: 'spacer' }),
    renderJobs(),
  );
}

function cdTitle() {
  const r = S.cd.releases?.[S.cdEdit?.rel ?? 0];
  return S.cdEdit?.title || r?.title || '';
}

function renderJobs() {
  const now = Date.now() / 1000;
  const list = S.jobs.filter((j) => j.state !== 'done' || now - (j.finished || now) < 4);
  if (!list.length) return null;
  return h('div', { class: 'jobs' }, list.map((j) => {
    const d = devById(j.device_id);
    return h('div', { class: `job ${j.state}`, title: j.error || '' },
      h('span', { class: 't' }, j.kind === 'rip' ? '◉ ' : j.kind === 'remove' ? '− ' : '', j.title || ''),
      j.state === 'error'
        ? tipBtn('x', '閉じる', () => api('DELETE', `/jobs/${j.id}`).then(poll), 'icon-btn')
        : j.state === 'done' ? h('span', { style: { color: 'var(--ok)', display: 'flex' } }, ic('check'))
          : h('span', { class: 'num', style: { color: d ? devColor(d) : 'inherit' } }, `${Math.round(j.progress * 100)}`),
      h('div', { class: 'bar' }, h('i', { style: { width: `${j.progress * 100}%` } })));
  }));
}

/* ================================================================ top bar */
function renderTop() {
  const d = devById(S.view);
  const sig = JSON.stringify([S.view, d?.nickname, d?.color, d?.usage?.free, d?.mounted, d?.connected]);
  if (sig === S.sigs.top) return;
  S.sigs.top = sig;
  const top = $('top');
  const search = top.querySelector('.search') || h('label', { class: 'search' }, ic('search'),
    h('input', { type: 'search', placeholder: '/', 'aria-label': '検索', oninput: (e) => { S.q = e.target.value; renderGrid(true); } }));
  let ctx = null;
  if (d) {
    ctx = h('button', { class: 'ctx', onclick: () => openDevice(d.id), title: '設定' },
      h('span', { class: d.mounted ? 'dot' : d.connected ? 'dot ring' : 'dot off', vars: { '--c': devColor(d) } }),
      d.usage ? h('span', { class: 'num' }, gb(d.usage.free)) : d.connected ? null : h('span', {}, ago(d.last_seen)));
  }
  top.replaceChildren(search, h('div', { class: 'spacer' }), ctx,
    h('button', { class: 'btn primary square', title: '追加', 'aria-label': '追加', onclick: (e) => pickFiles(e.shiftKey) }, ic('plus')));
}

/* ================================================================ grid */
const cards = new Map();

function artUrl(a, kind = 'thumb') { return a.has_art ? `/api/albums/${a.id}/art/${kind}?r=${a.art_rev}` : null; }

function coverEl(a, kind = 'thumb') {
  const u = artUrl(a, kind);
  return u ? h('img', { src: u, alt: '', loading: 'lazy', draggable: 'false' })
    : h('div', { class: 'placeholder-art' }, ic('disc'));
}

function makeCard(a) {
  const el = h('div', { class: 'card', draggable: 'true' });
  el.addEventListener('dragstart', (e) => {
    e.dataTransfer.setData('application/x-album', a.id);
    e.dataTransfer.effectAllowed = 'copy';
  });
  el.addEventListener('click', () => openAlbum(a.id));
  el._a = null;
  return el;
}

function updateCard(el, a) {
  const view = devById(S.view);
  const p = view ? a.placements.find((x) => x.device_id === view.id) : null;
  const job = view ? jobFor(a.id, view.id) : null;
  const sig = JSON.stringify([a.title, a.albumartist, a.art_rev, a.has_art, a.placements, S.view,
    view?.mounted, job && Math.round(job.progress * 40), S.fresh.has(a.id), S.devices.map((d) => d.color)]);
  if (el._sig === sig) return;
  el._sig = sig;
  el.className = ['card', view && !p && 'absent', S.fresh.has(a.id) && 'fresh'].filter(Boolean).join(' ');
  const cv = h('div', { class: 'cv' }, coverEl(a));
  if (job) cv.append(h('div', { class: 'prog' }, h('i', { style: { width: `${job.progress * 100}%` } })));
  else if (view?.mounted) {
    // Quick toggle (§6): + sends, ✓ is present (press twice to take off), ↻ needs an update.
    const state = p?.state;
    const qt = h('button', {
      class: `qt${state === 'synced' ? ' on' : ''}${state === 'stale' ? ' warn' : ''}`,
      title: state === 'synced' ? '取り除く' : state === 'stale' ? '更新' : '転送',
      onclick: (e) => {
        e.stopPropagation();
        if (state === 'synced') arm(qt, () => unplace(a.id, view.id));
        else place(a.id, view.id);
      },
    }, ic(state === 'synced' ? 'check' : state === 'stale' ? 'sync' : 'plus'));
    if (state === 'synced') {
      new MutationObserver(() => qt.replaceChildren(ic(qt.classList.contains('armed') ? 'x' : 'check')))
        .observe(qt, { attributes: true, attributeFilter: ['class'] });
    }
    cv.append(qt);
  }
  const dots = !view ? h('span', { class: 'dots' }, registered().map((d) => {
    const pl = a.placements.find((x) => x.device_id === d.id);
    if (!pl) return null;
    return h('span', { class: pl.state === 'synced' ? 'dot' : `dot ring${pl.state === 'busy' ? ' pulse' : ''}`,
      vars: { '--c': devColor(d) }, title: d.nickname });
  })) : null;
  el.replaceChildren(cv, h('div', { class: 'meta' },
    h('div', { class: 't' }, a.title || '—'),
    h('div', { class: 'a' }, a.albumartist || ''), dots));
}

function renderGrid() {
  const grid = $('grid');
  const q = fold(S.q);
  const list = S.albums.filter((a) => !q || fold(`${a.title} ${a.albumartist} ${a.year} ${a.genre}`).includes(q));
  if (!S.albums.length) {
    if (!grid.querySelector('.empty')) {
      cards.clear();
      grid.replaceChildren(h('button', { class: 'empty', style: { gridColumn: '1 / -1' }, onclick: () => pickFiles() },
        ic('upload'), h('span', {}, 'ファイルやフォルダをドロップ')));
    }
    return;
  }
  grid.querySelector('.empty')?.remove();
  const keep = new Set(list.map((a) => a.id));
  for (const [id, el] of cards) if (!keep.has(id)) { el.remove(); cards.delete(id); }
  // Order never changes between views, so a cover stays where your eye left it (§6).
  let prev = null;
  for (const a of list) {
    let el = cards.get(a.id);
    if (!el) { el = makeCard(a); cards.set(a.id, el); }
    updateCard(el, a);
    const want = prev ? prev.nextSibling : grid.firstChild;
    if (want !== el) grid.insertBefore(el, want);
    prev = el;
  }
}

/* ================================================================ transfer */
async function place(albumId, devId) {
  await api('POST', `/albums/${albumId}/devices/${devId}`);
  poll0();
}
async function unplace(albumId, devId) {
  await api('DELETE', `/albums/${albumId}/devices/${devId}`);
  poll0();
}
async function mount(d) { await api('POST', `/devices/${d.id}/mount`); poll0(); }
async function unmount(d) { await api('POST', `/devices/${d.id}/unmount`); toast(`${d.nickname}`); poll0(); }
async function registerDevice(d) {
  const r = await api('POST', '/devices', { key: d.key });
  await poll0();
  setView(r.id);
  openDevice(r.id, true);
}
let quick;
function poll0() { clearTimeout(quick); return new Promise((res) => (quick = setTimeout(async () => {
  try {
    const st = await fetch('/api/state').then((r) => r.json());
    Object.assign(S, { devices: st.devices, jobs: st.jobs, cd: st.cd });
    if (st.rev !== S.rev) { S.rev = st.rev; await loadAlbums(); }
    renderSide(); renderTop(); renderGrid(); refreshSheet();
  } catch {}
  res();
}, 80))); }

/* ================================================================ upload */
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
$('dropzone').append(ic('upload'));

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

function upload(files, toDevice = null) {
  if (!files.length) return;
  const fd = new FormData();
  for (const [f, path] of files) { fd.append('files', f, f.name); fd.append('paths', path); }
  const bar = $('loadbar');
  bar.style.opacity = 1; bar.style.width = '2%';
  const xhr = new XMLHttpRequest();
  xhr.open('POST', '/api/upload');
  // Upload is ~90% of the bar; tagging/artwork on the server is the rest.
  xhr.upload.onprogress = (e) => { if (e.lengthComputable) bar.style.width = `${(e.loaded / e.total) * 90}%`; };
  xhr.onload = async () => {
    bar.style.width = '100%';
    setTimeout(() => { bar.style.opacity = 0; setTimeout(() => (bar.style.width = 0), 300); }, 200);
    if (xhr.status !== 200) { toast(xhr.statusText || 'upload failed', true); return; }
    const { albums } = JSON.parse(xhr.responseText);
    if (!albums.length) { toast('音声ファイルがありません', true); return; }
    S.fresh = new Set(albums);
    setTimeout(() => { S.fresh.clear(); renderGrid(); }, 1800);
    await loadAlbums(); renderGrid(); renderSide();
    if (toDevice) for (const id of albums) await place(id, toDevice);
    openAlbum(albums[0]);
    cards.get(albums[0])?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  };
  xhr.onerror = () => { bar.style.opacity = 0; toast('upload failed', true); };
  xhr.send(fd);
}

/* ================================================================ sheet */
const sheet = $('sheet');
function openSheet(content, foot) {
  sheet.replaceChildren(
    tipBtn('x', '閉じる', closeSheet, 'icon-btn lg close'),
    h('div', { class: 'body' }, content), foot ? h('div', { class: 'foot' }, foot) : null);
  sheet.classList.add('open');
  $('scrim').classList.add('on');
}
function closeSheet() {
  sheet.classList.remove('open');
  $('scrim').classList.remove('on');
  S.sheet = null; S.album = null;
}
$('scrim').addEventListener('click', closeSheet);
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && S.sheet) { if (S.sheet.sub) { S.sheet.sub = null; renderSheetNow(); } else closeSheet(); }
  if (e.key === '/' && !/INPUT|TEXTAREA/.test(document.activeElement?.tagName)) {
    e.preventDefault(); document.querySelector('.search input')?.focus();
  }
});

function refreshSheet() {
  if (!S.sheet) return;
  if (S.sheet.type === 'album') refreshAlbumLive();
  if (S.sheet.type === 'device') refreshDeviceLive();
  if (S.sheet.type === 'cd') refreshCDLive();
}
function renderSheetNow() {
  if (S.sheet?.type === 'album') renderAlbum();
  else if (S.sheet?.type === 'device') renderDevice();
  else if (S.sheet?.type === 'cd') renderCD();
}

/* Inline editable text (§4). Saves on change; Enter commits, Esc reverts. */
function ed(value, placeholder, cls, save, extra = {}) {
  const el = h('input', { class: `ed ${cls}`, value: value ?? '', placeholder, spellcheck: 'false',
    'aria-label': placeholder, ...extra });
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

/* ---------------------------------------------------------------- album */
async function openAlbum(id) {
  S.sheet = { type: 'album', id };
  S.album = await api('GET', `/albums/${id}`);
  renderAlbum();
}

function albumFacts(a) {
  const dur = a.tracks.reduce((s, t) => s + t.duration, 0);
  const fmts = [...new Set(a.tracks.map((t) => [t.codec, t.bits && t.sample_rate ? `${t.bits}/${t.sample_rate / 1000}` : ''].filter(Boolean).join(' ')))];
  return [h('span', { class: 'num' }, `${a.tracks.length}`), h('span', { class: 'sep' }, '·'),
    h('span', { class: 'num' }, mmss(dur)), ...fmts.slice(0, 3).map((f) => h('span', { class: 'tag' }, f))];
}

function renderAlbum() {
  const a = S.album;
  if (!a) return;
  if (S.sheet.sub === 'art') return renderArtSearch(a.albumartist, a.title, async (url) => {
    const fd = new FormData(); fd.append('url', url);
    S.album = await api('PUT', `/albums/${a.id}/art`, fd);
    S.sheet.sub = null; renderAlbum(); poll0();
  });
  const save = (k) => async (v) => { S.album = { ...await api('PATCH', `/albums/${a.id}`, { [k]: v }) }; afterAlbumSave(); };
  const cover = h('div', { class: 'cover' }, coverEl(a, 'cover'),
    h('div', { class: 'ov' },
      tipBtn('upload', '画像を選ぶ', () => pickArt((f) => setAlbumArt(f))),
      tipBtn('globe', 'オンラインで探す', () => { S.sheet.sub = 'art'; renderAlbum(); }),
      a.has_art ? tipBtn('trash', '画像を外す', async () => { S.album = await api('DELETE', `/albums/${a.id}/art`); renderAlbum(); poll0(); }) : null));
  dropImage(cover, (f) => setAlbumArt(f));
  const head = h('div', { class: 'head' }, cover, h('div', { class: 'fields' },
    ed(a.title, 'タイトル', 'h1', save('title')),
    ed(a.albumartist, 'アーティスト', 'h2', save('albumartist'), { id: 'aa' }),
    h('div', { class: 'row-inline' },
      ed(a.year, '年', 'sm num', save('year'), { style: 'width:7ch', inputmode: 'numeric' }),
      ed(a.genre, 'ジャンル', 'sm', save('genre'), { style: 'width:16ch' })),
    h('div', { class: 'facts', id: 'facts' }, albumFacts(a))));
  openSheet([head, h('div', { class: 'chips', id: 'chips' }, albumChips(a)),
    h('div', { class: 'tracks', id: 'tracks' }, trackRows(a))],
    [h('button', { class: 'icon-btn danger', title: 'ライブラリから削除', 'aria-label': 'ライブラリから削除',
      onclick: (e) => arm(e.currentTarget, async () => { await api('DELETE', `/albums/${a.id}`); closeSheet(); poll0(); }) }, ic('trash')),
    h('div', { class: 'spacer' })]);
}

function afterAlbumSave() {
  const a = S.album;
  $('facts')?.replaceChildren(...albumFacts(a));
  $('chips')?.replaceChildren(...albumChips(a));
  // Track artist fields show the album artist as an inherited placeholder.
  document.querySelectorAll('#tracks .tr .ed.sm').forEach((i) => (i.placeholder = a.albumartist || 'アーティスト'));
  poll0();
}

async function setAlbumArt(file) {
  const fd = new FormData(); fd.append('file', file);
  S.album = await api('PUT', `/albums/${S.album.id}/art`, fd);
  renderAlbum(); poll0();
}

function albumChips(a) {
  return registered().map((d) => {
    const p = a.placements.find((x) => x.device_id === d.id);
    const job = jobFor(a.id, d.id);
    const state = job ? 'busy' : p?.state;
    const cls = ['chip', state === 'synced' && 'on', state === 'stale' && 'on stale', state === 'busy' && 'on busy',
      !d.mounted && 'unavail'].filter(Boolean).join(' ');
    const chip = h('button', { class: cls, vars: { '--c': devColor(d), '--p': `${(job?.progress || 0) * 100}%` },
      title: state === 'synced' ? '取り除く' : state === 'stale' ? '更新' : '転送' },
      h('span', { class: p || job ? 'dot' : 'dot ring' }), h('span', {}, d.nickname),
      state === 'stale' ? ic('sync') : null);
    chip.addEventListener('click', () => {
      if (state === 'busy') return;
      if (state === 'synced') arm(chip, () => unplace(a.id, d.id));
      else place(a.id, d.id);
    });
    new MutationObserver(() => {
      const armed = chip.classList.contains('armed');
      chip.querySelector('svg')?.remove();
      if (armed) chip.append(ic('x'));
    }).observe(chip, { attributes: true, attributeFilter: ['class'] });
    return chip;
  });
}

function parseNo(v) {
  const m = String(v).trim().match(/^(?:(\d+)\s*[-.:]\s*)?(\d+)$/);
  return m ? { disc: m[1] ? +m[1] : undefined, track: +m[2] } : null;
}

function trackRows(a) {
  const multi = Math.max(...a.tracks.map((t) => t.disc), 1) > 1;
  const rows = [];
  let disc = null;
  for (const t of a.tracks) {
    if (multi && t.disc !== disc) { disc = t.disc; rows.push(h('div', { class: 'disc num' }, `Disc ${disc}`)); }
    const no = multi ? `${t.disc}-${String(t.track).padStart(2, '0')}` : String(t.track).padStart(2, '0');
    const saveT = (k) => async (v) => {
      const body = k === 'no' ? parseNo(v) : { [k]: v };
      if (!body) throw new Error('bad');
      S.album = await api('PATCH', `/tracks/${t.id}`, body);
      if (k === 'no') { $('tracks').replaceChildren(...trackRows(S.album)); }
      afterAlbumSave();
    };
    // Own artwork shows; inherited artwork is simply absent (the album cover already says it).
    const ta = h('div', { class: `ta${t.has_art ? '' : ' inherit'}`, title: '曲の画像' },
      t.has_art ? h('img', { src: `/api/tracks/${t.id}/art?r=${a.art_rev}`, alt: '' }) : null,
      h('button', { class: 'x', 'aria-label': t.has_art ? '曲の画像を外す' : '曲の画像を選ぶ',
        onclick: async () => {
          if (t.has_art) { S.album = await api('DELETE', `/tracks/${t.id}/art`); $('tracks').replaceChildren(...trackRows(S.album)); afterAlbumSave(); }
          else pickArt((f) => setTrackArt(t.id, f));
        } }, ic(t.has_art ? 'x' : 'upload')));
    dropImage(ta, (f) => setTrackArt(t.id, f));
    rows.push(h('div', { class: 'tr', 'data-id': t.id },
      ta,
      ed(no, '#', 'no num', saveT('no'), { inputmode: 'numeric' }),
      ed(t.title, 'タイトル', '', saveT('title')),
      ed(t.artist, a.albumartist || 'アーティスト', 'sm', saveT('artist')),
      h('span', { class: 'dur num', title: [t.codec, t.bits && `${t.bits}bit`, t.sample_rate && `${t.sample_rate / 1000}kHz`].filter(Boolean).join(' ') }, mmss(t.duration)),
      h('button', { class: 'icon-btn danger del', 'aria-label': '曲を削除', title: '曲を削除',
        onclick: (e) => arm(e.currentTarget, async () => {
          S.album = await api('DELETE', `/tracks/${t.id}`);
          $('tracks').replaceChildren(...trackRows(S.album)); afterAlbumSave();
        }) }, ic('trash'))));
  }
  return rows;
}

async function setTrackArt(tid, file) {
  const fd = new FormData(); fd.append('file', file);
  S.album = await api('PUT', `/tracks/${tid}/art`, fd);
  $('tracks').replaceChildren(...trackRows(S.album)); afterAlbumSave();
}

async function refreshAlbumLive() {
  const a = S.album;
  if (!a || S.sheet.sub) return;
  const listed = S.albums.find((x) => x.id === a.id);
  if (!listed) return;
  const sig = JSON.stringify([listed.placements, S.jobs.filter((j) => j.album_id === a.id).map((j) => [j.state, Math.round(j.progress * 40)]),
    S.devices.map((d) => [d.id, d.mounted, d.nickname, d.color])]);
  if (sig === S.sigs.albumLive) return;
  S.sigs.albumLive = sig;
  a.placements = listed.placements;
  $('chips')?.replaceChildren(...albumChips(a));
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

// Paste an image while an album sheet is open → it becomes the cover.
document.addEventListener('paste', (e) => {
  if (S.sheet?.type !== 'album' || /INPUT/.test(document.activeElement?.tagName)) return;
  const f = [...(e.clipboardData?.files || [])].find((x) => x.type.startsWith('image/'));
  if (f) { e.preventDefault(); setAlbumArt(f); }
});

/* ---------------------------------------------------------------- artwork search */
function renderArtSearch(artist, album, onPick) {
  const grid = h('div', { class: 'artgrid' });
  const qa = h('input', { type: 'search', value: artist || '', placeholder: 'アーティスト' });
  const qb = h('input', { type: 'search', value: album || '', placeholder: 'タイトル' });
  const run = async () => {
    grid.replaceChildren(...Array.from({ length: 6 }, () => h('div', {}, h('div', { class: 'cv pulse' }))));
    const res = await api('GET', `/art/search?artist=${encodeURIComponent(qa.value)}&album=${encodeURIComponent(qb.value)}`);
    if (!res.length) { grid.replaceChildren(h('div', { class: 'sub', style: { gridColumn: '1/-1' } }, '—')); return; }
    grid.replaceChildren(...res.map((r) => {
      const img = h('img', { src: r.thumb, alt: '', loading: 'lazy' });
      const b = h('button', { onclick: () => onPick(r.full) },
        h('div', { class: 'cv' }, img, h('span', { class: 'src' }, h('span', { class: 'tag' }, r.source === 'caa' ? 'MB' : 'iT'))),
        h('div', { class: 't' }, r.title), h('div', { class: 'a' }, [r.artist, r.year].filter(Boolean).join(' · ')));
      img.addEventListener('error', () => b.remove());   // release groups without art
      return b;
    }));
  };
  [qa, qb].forEach((i) => i.addEventListener('keydown', (e) => e.key === 'Enter' && run()));
  openSheet(h('div', { class: 'artsearch' },
    tipBtn('left', '戻る', () => { S.sheet.sub = null; renderSheetNow(); }),
    h('div', { class: 'q' }, h('label', { class: 'search' }, ic('search'), qa), h('label', { class: 'search' }, ic('search'), qb)),
    grid));
  run();
}

/* ---------------------------------------------------------------- device */
function openDevice(id, focusName = false) {
  S.sheet = { type: 'device', id, focusName };
  renderDevice();
}

const TOKENS = ['{albumartist}', '{album}', '{discprefix}', '{track:02}', '{title}', '{artist}', '{year}', '{genre}', '{disc}'];

function renderDevice() {
  const d = devById(S.sheet.id);
  if (!d) return closeSheet();
  const c = devColor(d);
  const patch = async (body) => { await api('PATCH', `/devices/${d.id}`, body); await poll0(); };
  const root = h('input', { class: 'root', value: d.music_root, spellcheck: 'false', 'aria-label': 'ルート' });
  const tpl = h('input', { class: 'tpl', value: d.path_template, spellcheck: 'false', 'aria-label': 'テンプレート' });
  const preview = h('div', { class: 'preview' });
  let t;
  const refresh = () => {
    clearTimeout(t);
    t = setTimeout(async () => {
      const r = await api('POST', `/devices/${d.id}/preview`, { music_root: root.value, path_template: tpl.value });
      preview.replaceChildren(...r.paths.map((p) => h('div', {}, h('span', { class: 'root' }, '/'), p)));
    }, 200);
  };
  [root, tpl].forEach((i) => {
    i.addEventListener('input', refresh);
    i.addEventListener('change', () => patch({ music_root: root.value, path_template: tpl.value }));
    i.addEventListener('keydown', (e) => e.key === 'Enter' && i.blur());
  });
  refresh();
  const usage = d.usage;
  const automount = h('button', { class: 'switch', role: 'switch', 'aria-checked': String(d.automount),
    onclick: async (e) => { const v = e.currentTarget.getAttribute('aria-checked') !== 'true';
      e.currentTarget.setAttribute('aria-checked', String(v)); await patch({ automount: v }); } },
  h('span', { class: 'tr2' }), h('span', {}, '自動マウント'));
  const name = ed(d.nickname, d.model || 'DAP', 'h1', (v) => patch({ nickname: v }));
  openSheet([
    h('div', { class: 'dhead', vars: { '--c': c } },
      h('span', { class: `big ${d.mounted ? 'dot' : d.connected ? 'dot ring' : 'dot off'}`, id: 'ddot', vars: { '--c': c } }),
      h('div', {}, name,
        h('div', { class: 'sub' }, [d.vendor, d.model].filter(Boolean).join(' '),
          h('span', { class: 'faint num', id: 'dsub' }, deviceSub(d))))),
    h('div', { class: 'section', id: 'dcap', vars: { '--c': c } }, capacity(usage)),
    h('div', { class: 'section swatches' }, Array.from({ length: 8 }, (_, i) =>
      h('button', { class: 'sw', vars: { '--c': `var(--d${i})` }, 'aria-pressed': String(d.color === i), 'aria-label': `色 ${i + 1}`,
        onclick: async () => { await patch({ color: i }); renderDevice(); } }))),
    h('div', { class: 'section' },
      h('div', { class: 'path' }, h('span', { class: 'slash' }, '/'), root, h('span', { class: 'slash' }, '/'), tpl),
      h('div', { class: 'tokens' }, TOKENS.map((tok) => h('button', { class: 'token', onclick: () => {
        const s = tpl.selectionStart ?? tpl.value.length, e = tpl.selectionEnd ?? s;
        tpl.value = tpl.value.slice(0, s) + tok + tpl.value.slice(e);
        tpl.focus(); tpl.setSelectionRange(s + tok.length, s + tok.length);
        refresh(); patch({ path_template: tpl.value });
      } }, tok))),
      preview),
    h('div', { class: 'section' }, automount),
  ], [
    h('button', { class: 'icon-btn danger', title: '登録を解除', 'aria-label': '登録を解除',
      onclick: (e) => arm(e.currentTarget, async () => { await api('DELETE', `/devices/${d.id}`); closeSheet(); setView('library'); poll0(); }) }, ic('trash')),
    h('div', { class: 'spacer' }),
    h('span', { id: 'dmount' }, mountButton(d)),
  ]);
  if (S.sheet.focusName) { name.focus(); name.select(); S.sheet.focusName = false; }
}

function deviceSub(d) {
  return d.connected ? `  ${d.fstype}${d.label ? ` · ${d.label}` : ''}` : `  ${ago(d.last_seen)}`;
}
function capacity(u) {
  if (!u) return h('div', { class: 'capbar' });
  return [h('div', { class: 'capbar' }, h('i', { style: { width: `${(u.used / u.total) * 100}%` } })),
    h('div', { class: 'caprow num' }, h('span', {}, gb(u.used)), h('span', {}, gb(u.free)))];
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
  const sig = JSON.stringify([d.mounted, d.connected, d.usage, d.color]);
  if (sig === S.sigs.devLive) return;
  S.sigs.devLive = sig;
  const dot = $('ddot');
  if (dot) dot.className = `big ${d.mounted ? 'dot' : d.connected ? 'dot ring' : 'dot off'}`;
  $('dsub') && ($('dsub').textContent = deviceSub(d));
  $('dcap')?.replaceChildren(...[capacity(d.usage)].flat());
  $('dmount')?.replaceChildren(...[mountButton(d)].filter(Boolean));
}

/* ---------------------------------------------------------------- CD */
function openCD() {
  S.sheet = { type: 'cd' };
  renderCD();
}

function cdState() {
  const cd = S.cd;
  if (!S.cdEdit || S.cdEdit.discid !== cd.discid) {
    S.cdEdit = { discid: cd.discid, rel: 0, over: {}, tracks: {}, devices: new Set(registered().filter((d) => d.mounted).map((d) => d.id)),
      looked: cd.releases != null };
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

function renderCD() {
  const cd = S.cd;
  if (S.sheet.sub === 'art') {
    const m = cdMeta();
    return renderArtSearch(m.artist, m.title, (url) => { cdState().over.art_url = url; S.sheet.sub = null; renderCD(); });
  }
  if (cd.state !== 'disc') {
    openSheet(h('div', { class: 'empty', style: { margin: '20vh auto', cursor: 'default' } },
      ic('disc', cd.state === 'open' ? '' : 'pulse')));
    S.sigs.cdLive = null;
    return;
  }
  const e = cdState();
  const m = cdMeta();
  const rels = cd.releases;
  const set = (k) => async (v) => { e.over[k] = v; renderSide(true); };
  const cover = h('div', { class: 'cover' },
    m.art_preview ? h('img', { src: m.art_preview, alt: '' }) : h('div', { class: 'placeholder-art' }, ic('disc', rels == null ? 'spin' : '')),
    h('div', { class: 'ov' }, tipBtn('globe', 'オンラインで探す', () => { S.sheet.sub = 'art'; renderCD(); })));
  const relNav = rels && rels.length > 1 ? h('div', { class: 'rel' },
    tipBtn('left', '前の候補', () => { e.rel = (e.rel + rels.length - 1) % rels.length; e.over = {}; e.tracks = {}; renderCD(); }),
    h('span', { class: 'num' }, `${e.rel + 1}/${rels.length}`),
    tipBtn('right', '次の候補', () => { e.rel = (e.rel + 1) % rels.length; e.over = {}; e.tracks = {}; renderCD(); }),
    h('span', { class: 'tag', style: { marginLeft: '6px' } }, [rels[e.rel].country, rels[e.rel].discs > 1 ? `${rels[e.rel].disc}/${rels[e.rel].discs}` : ''].filter(Boolean).join(' ') || '—')) : null;
  const head = h('div', { class: 'head' }, cover, h('div', { class: 'fields' },
    relNav,
    ed(m.title, 'タイトル', 'h1', set('title')),
    ed(m.artist, 'アーティスト', 'h2', async (v) => { e.over.artist = v; document.querySelectorAll('#cdtracks .ed.sm').forEach((i) => (i.placeholder = v || 'アーティスト')); }),
    h('div', { class: 'row-inline' },
      ed(m.year, '年', 'sm num', set('year'), { style: 'width:7ch' }),
      ed(m.genre, 'ジャンル', 'sm', set('genre'), { style: 'width:16ch' })),
    h('div', { class: 'facts' }, h('span', { class: 'num' }, `${m.tracks.length}`), h('span', { class: 'sep' }, '·'),
      h('span', { class: 'num' }, mmss(m.tracks.reduce((s, t) => s + t.duration, 0))), h('span', { class: 'tag' }, 'FLAC 16/44.1'))));
  const chips = h('div', { class: 'chips', id: 'cdchips' }, cdChips());
  const tracks = h('div', { class: 'tracks', id: 'cdtracks' }, m.tracks.map((t, i) => h('div', { class: 'tr', 'data-i': i },
    h('span', {}),
    h('span', { class: 'no num', style: { padding: '2px 4px' } }, String(i + 1).padStart(2, '0')),
    ed(t.title, `Track ${i + 1}`, '', async (v) => { (e.tracks[i] ||= {}).title = v; }),
    ed(t.artist, m.artist || 'アーティスト', 'sm', async (v) => { (e.tracks[i] ||= {}).artist = v; }),
    h('span', { class: 'dur num' }, mmss(t.duration)), h('span', {}))));
  openSheet([head, chips, tracks], [
    tipBtn('eject', '取り出す', () => api('POST', '/cd/eject').then(poll0), 'icon-btn'),
    h('div', { style: { flex: 1 }, id: 'cdgo' }, ripButton()),
  ]);
  S.sigs.cdLive = null;
  refreshCDLive();
}

function cdChips() {
  const e = cdState();
  return registered().map((d) => {
    const on = e.devices.has(d.id);
    return h('button', { class: `chip${on ? ' on' : ''}${d.mounted ? '' : ' unavail'}`, vars: { '--c': devColor(d) },
      onclick: () => { on ? e.devices.delete(d.id) : e.devices.add(d.id); $('cdchips').replaceChildren(...cdChips()); } },
    h('span', { class: on ? 'dot' : 'dot ring' }), h('span', {}, d.nickname));
  });
}

function ripButton() {
  const job = cdJob();
  const m = S.cd.tracks ? cdMeta() : null;
  if (job) {
    return h('button', { class: 'btn block progress', vars: { '--p': `${job.progress * 100}%` } },
      ic('disc', 'spin'), h('span', { class: 'num' }, job.detail || ''), h('span', { class: 'aux num' }, `${Math.round(job.progress * 100)}%`));
  }
  return h('button', { class: 'btn primary block', disabled: !m, onclick: rip },
    ic('down'), h('span', {}, '取り込む'), m ? h('span', { class: 'aux num' }, mmss(m.tracks.reduce((s, t) => s + t.duration, 0))) : null);
}

async function rip() {
  const e = cdState();
  // Commit whatever field still has focus before reading values.
  document.activeElement?.blur?.();
  await new Promise((r) => setTimeout(r, 30));
  const meta = cdMeta();
  await api('POST', '/cd/rip', { meta: { ...meta, tracks: meta.tracks.map(({ title, artist }) => ({ title, artist })) },
    devices: [...e.devices].filter((id) => devById(id)?.mounted), eject: true });
  poll0();
}

function refreshCDLive() {
  if (S.sheet?.type !== 'cd' || S.sheet.sub) return;
  const cd = S.cd;
  const job = cdJob();
  const e = S.cdEdit;
  // Lookup finished or disc changed → rebuild once (unless the user started typing).
  const looked = cd.releases != null;
  if (cd.state === 'disc' && (!e || e.discid !== cd.discid || (looked && !e.looked))) {
    if (e && e.discid === cd.discid) e.looked = true;
    if (!e || !Object.keys(e.over).length) return renderCD();
  }
  if ((cd.state === 'disc') !== !!$('cdgo')) return renderCD();
  const sig = JSON.stringify([job && [job.state, job.track, Math.round(job.progress * 100)], S.devices.map((d) => [d.mounted, d.nickname])]);
  if (sig === S.sigs.cdLive) return;
  S.sigs.cdLive = sig;
  $('cdgo')?.replaceChildren(ripButton());
  // While ripping, the metadata is already committed: freeze what can no longer change.
  sheet.querySelectorAll('.head, #cdtracks, #cdchips').forEach((el) => el.toggleAttribute('inert', !!job));
  $('cdchips')?.replaceChildren(...cdChips());
  document.querySelectorAll('#cdtracks .tr').forEach((row) => {
    const i = +row.dataset.i;
    row.classList.toggle('cur', !!job && job.track === i);
    row.classList.toggle('done', !!job && job.track > i);
  });
}

/* ================================================================ boot */
(async function boot() {
  await loadAlbums();
  renderSide(); renderTop(); renderGrid();
  poll();
})();
