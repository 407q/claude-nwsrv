/* The whole UI state in one store. The server pushes what changes on its own
   (devices, jobs, CD, a revision counter) over /api/events; library data is
   refetched only when the revision moves. */
import { slotName } from './lib/format';
import type { ComponentType } from 'react';
import { create } from 'zustand';
import type { AlbumDetail, Album, Backup, CdStatus, Device, Formats, Job, Playlist, PlaylistSummary, Settings, Track, TrayAlbum, Upload, Playable } from './lib/types';

export const LIB_VIEWS = ['albums', 'artists', 'songs', 'genres', 'playlists'];

export type Sheet =
  | { type: 'album'; src: 'device' | 'tray'; id: string; sub?: null | 'art' | { track: string } }
  | { type: 'device'; id: string }
  | { type: 'settings' }
  | { type: 'cdart' };

export interface Pop { anchor: HTMLElement; Body: ComponentType; up?: boolean; width?: number }

export interface SetupDraft {
  key: string; nickname: string; twin?: string; color: number; default_format: string; convert_uploads: boolean;
  music_root: string; path_template: string; playlist_dir: string; playlist_ext: string; playlist_enc: string;
  playlist_paths: string; playlist_sep: string; playable: Playable;
}

export interface CdEdit {
  discid?: string; rel: number; over: Record<string, string>; tracks: Record<number, { title?: string; artist?: string }>; looked: boolean;
}

/** Search results from the server, in order of relevance. */
export interface Hits { q: string; tracks: string[]; albums: string[] }

interface State {
  devices: Device[]; jobs: Job[]; cd: CdStatus; rev: number; trayCount: number;
  settings: Settings | null; formats: Formats | null;
  dev: string | null; view: string;
  albums: Album[]; playlists: PlaylistSummary[]; tracks: Track[]; trayList: TrayAlbum[]; pl: Playlist | null;
  uploads: Upload[];
  q: string; hits: Hits | null;
  sel: Set<string>; selKind: 'album' | 'track';
  sheet: Sheet | null; album: AlbumDetail | null;
  facet: { artists: string | null; genres: string | null };
  sort: { key: string; dir: number };
  setup: SetupDraft | null;
  cdEdit: CdEdit | null;
  pop: Pop | null;
  toast: { msg: string; err: boolean; n: number } | null;
  dialog: ComponentType | null;
  backups: Backup[] | null;
}

const store = (k: string, v: string) => { try { localStorage.setItem(k, v); } catch { /* private mode */ } };
const load = (k: string) => { try { return localStorage.getItem(k); } catch { return null; } };

export const useS = create<State>(() => ({
  devices: [], jobs: [], cd: { state: 'none' }, rev: -1, trayCount: 0, settings: null, formats: null,
  dev: load('dev') || null, view: load('view') || 'albums',
  albums: [], playlists: [], tracks: [], trayList: [], pl: null, uploads: [],
  q: '', hits: null, sel: new Set(), selKind: 'album', sheet: null, album: null,
  facet: { artists: null, genres: null }, sort: { key: 'artist', dir: 1 }, setup: null, cdEdit: null,
  pop: null, toast: null, dialog: null, backups: null,
}));

export const S = () => useS.getState();
export const set = (p: Partial<State>) => useS.setState(p);

/* ---------------------------------------------------------------- derived */
type St = Pick<State, 'devices' | 'dev' | 'jobs'>;
export const connected = (s: St = S()) => s.devices.filter((d) => d.registered && d.connected);
export const candidates = (s: St = S()) => s.devices.filter((d) => !d.registered);
// Unregistered volumes have no id: never let null match null.
export const devById = (id: string | null | undefined, s: St = S()) => (id ? s.devices.find((d) => d.id === id) : undefined);
export const cur = (s: St = S()) => { const d = devById(s.dev, s); return d && d.registered && d.connected ? d : null; };
export const live = (s: St = S()) => !!cur(s)?.mounted;
export const cdJob = (s: St = S()) => s.jobs.find((j) => j.lane === 'cd' && (j.state === 'running' || j.state === 'queued'));
export const devJobs = (id: string, s: St = S()) => s.jobs.filter((j) => j.lane === id && (j.state === 'running' || j.state === 'queued'));
export const dotCls = (d: Device | null | undefined) => (!d || !d.registered ? 'dot new' : !d.connected ? 'dot off' : d.mounted ? 'dot' : 'dot ring');
export const isLib = (v = S().view) => LIB_VIEWS.includes(v) || v.startsWith('pl:');

/** Hooks that re-render only when the answer changes. */
export const useCur = () => useS((s) => cur(s));
export const useLive = () => useS((s) => live(s));

/* ---------------------------------------------------------------- toast, popover */
export function toast(msg: string, err = false) {
  set({ toast: { msg, err, n: (S().toast?.n ?? 0) + 1 } });
}
export function popover(anchor: HTMLElement, Body: ComponentType, opts: { up?: boolean; width?: number } = {}) {
  closePop();
  anchor.setAttribute('aria-expanded', 'true');
  set({ pop: { anchor, Body, ...opts } });
}
export function closePop() {
  const p = S().pop;
  if (!p) return;
  p.anchor.setAttribute('aria-expanded', 'false');
  set({ pop: null });
}

/* ---------------------------------------------------------------- api */
export async function api<T = any>(method: string, path: string, body?: unknown): Promise<T> {
  const opt: RequestInit = { method, headers: {} };
  if (body instanceof FormData) opt.body = body;
  else if (body !== undefined) { opt.body = JSON.stringify(body); (opt.headers as Record<string, string>)['content-type'] = 'application/json'; }
  const r = await fetch(`/api${path}`, opt);
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch { /* not json */ }
    toast(msg, true);
    throw new Error(msg);
  }
  return r.json();
}

/* ---------------------------------------------------------------- sync */
let lastState = '';
let queue: Promise<void> = Promise.resolve();
let newest: unknown = null;

/** Apply one state snapshot, in order, skipping any that a newer one replaced. */
export function applyState(st: any): Promise<void> {
  newest = st;
  queue = queue.then(() => (newest === st ? apply(st) : undefined)).catch(() => { /* next one will do */ });
  return queue;
}

/** Fetch the state now (after an action, or when the view needs fresh data). */
export async function syncState() {
  await applyState(await fetch('/api/state').then((r) => r.json()));
}

async function apply(st: any) {
  const prevCd = cdJob();
  // Only touch the store when something in it differs.
  const sig = JSON.stringify([st.devices, st.jobs, st.cd, st.tray]);
  if (sig !== lastState) { lastState = sig; set({ devices: st.devices, jobs: st.jobs, cd: st.cd, trayCount: st.tray }); }
  let s = S();
  // The current DAP is always a connected one; without any, the library is closed (DESIGN.md §10).
  if (!cur()) {
    const pick = connected().find((d) => d.mounted) || connected()[0];
    setDev(pick ? pick.id : null, false);
    set({ rev: -1 });   // the library on screen belonged to another DAP
  }
  s = S();
  if (s.view.startsWith('setup:') && !candidates().some((d) => d.key === s.view.slice(6))) setView(cur() ? 'albums' : 'tray', false);
  if (s.view === 'cd' && !s.cd.drive) setView(cur() ? 'albums' : 'tray', false);
  if (st.rev !== S().rev) { set({ rev: st.rev }); await refreshData(); refreshOpenAlbum(); }
  if (prevCd && !cdJob()) {
    const done = S().jobs.find((j) => j.id === prevCd.id);
    if (done?.state === 'done' && S().view === 'cd') setView('tray');
  }
}

export async function refreshData() {
  const get = (u: string) => fetch(u).then((r) => (r.ok ? r.json() : null));
  const s = S();
  const out: Partial<State> = {};
  const tasks: Promise<unknown>[] = [get(`/api/tray?device=${cur()?.id || ''}`).then((x) => (out.trayList = x || []))];
  const d = cur();
  if (d) {
    tasks.push(get(`/api/devices/${d.id}/albums`).then((x) => (out.albums = x || [])));
    tasks.push(get(`/api/devices/${d.id}/playlists`).then((x) => (out.playlists = x || [])));
    if (s.view === 'songs') tasks.push(get(`/api/devices/${d.id}/tracks`).then((x) => (out.tracks = x || [])));
    if (s.q.trim()) tasks.push(fetchHits(d.id!, s.q).then((x) => (out.hits = x)));
  } else Object.assign(out, { albums: [], playlists: [], tracks: [], hits: null });
  const pid = s.view.startsWith('pl:') ? s.view.slice(3) : null;
  if (pid) tasks.push(get(`/api/playlists/${pid}`).then((x) => (out.pl = x)));
  if (s.sheet?.type === 'settings') tasks.push(get('/api/backups').then((x) => (out.backups = x)));
  await Promise.all(tasks);
  if (pid && !out.pl) { out.view = 'playlists'; store('view', 'playlists'); }
  const pool = (S().selKind === 'track' ? out.tracks ?? s.tracks : out.albums ?? s.albums) as { id: string }[];
  const sel = new Set([...S().sel].filter((id) => pool.some((a) => a.id === id)));
  if (sel.size !== S().sel.size) out.sel = sel;
  set(out);
}

const fetchHits = (devId: string, q: string): Promise<Hits> =>
  fetch(`/api/devices/${devId}/search?q=${encodeURIComponent(q)}`).then((r) => r.json()).then((r) => ({ q, ...r }));

/* Typing in the search box: ask the server once the typing pauses. */
let searchTimer: ReturnType<typeof setTimeout> | undefined;
export function setQuery(q: string) {
  const s = S();
  const patch: Partial<State> = { q };
  // Results come in order of relevance; a column header can still re-sort them.
  if (q.trim() && !s.q.trim()) patch.sort = { key: 'rel', dir: 1 };
  if (!q.trim() && s.sort.key === 'rel') patch.sort = { key: 'artist', dir: 1 };
  if (!q.trim()) patch.hits = null;
  set(patch);
  clearTimeout(searchTimer);
  const d = cur();
  if (!q.trim() || !d) return;
  searchTimer = setTimeout(async () => {
    const hits = await fetchHits(d.id!, q);
    if (S().q === q) set({ hits });
  }, 110);
}

export function setDev(id: string | null, fetchNow = true) {
  const s = S();
  if (s.dev === id) return;
  store('dev', id || '');
  const patch: Partial<State> = { dev: id, sel: new Set(), facet: { artists: null, genres: null }, hits: null };
  if (s.view.startsWith('pl:')) { patch.view = 'playlists'; store('view', 'playlists'); }
  set(patch);
  if (fetchNow) { set({ rev: -1 }); syncState(); }
}

export function setView(v: string, sync = true) {
  store('view', v.startsWith('setup:') ? 'albums' : v);
  const patch: Partial<State> = { view: v, sel: new Set() };
  if (v.startsWith('pl:')) patch.pl = null;
  set(patch);
  if (v.startsWith('setup:')) startSetup(v.slice(6));
  closeSheet();
  if (sync) { set({ rev: -1 }); syncState(); }
}

export function toggleSel(id: string, kind: 'album' | 'track' = 'album') {
  const s = S();
  const sel = new Set(s.selKind === kind ? s.sel : []);
  sel.has(id) ? sel.delete(id) : sel.add(id);
  set({ sel, selKind: kind });
}
export const clearSel = () => set({ sel: new Set() });

/* ---------------------------------------------------------------- setup a new DAP */
export const registeredCount = () => S().devices.filter((d) => d.registered).length;
/** The first colour no DAP has yet: the colour is how they are told apart. */
function freeColor() {
  const used = new Set(S().devices.filter((d) => d.registered).map((d) => d.color % 8));
  return [0, 1, 2, 3, 4, 5, 6, 7].find((c) => !used.has(c)) ?? registeredCount() % 8;
}
const TWIN_FIELDS = ['default_format', 'convert_uploads', 'playable', 'music_root', 'path_template',
  'playlist_dir', 'playlist_ext', 'playlist_enc', 'playlist_paths', 'playlist_sep'] as const;
export function startSetup(key: string) {
  const c = S().devices.find((d) => d.key === key);
  if (!c) return;
  const st = S().settings;
  const slot = c.lun ? slotName(c) : '';
  // Another volume of the same body is set up already: what it plays and how it files things is the same.
  const twin = S().devices.find((d) => d.registered && d.unit && d.unit === c.unit);
  set({ setup: {
    key, nickname: [c.model || c.label || 'DAP', slot].filter(Boolean).join(' '), twin: twin?.nickname, color: freeColor(), default_format: 'keep', convert_uploads: false,
    music_root: st?.default_root || 'Music', path_template: st?.default_template || '{albumartist}/{album}/{discprefix}{track:02} {title}',
    playlist_dir: st?.default_playlist_dir || 'Playlists', playlist_ext: 'm3u8', playlist_enc: 'utf-8', playlist_paths: 'relative', playlist_sep: '/',
    
    playable: Object.fromEntries(Object.keys(S().formats || {}).map((f) => [f, { rate: 0, bits: 0 }])),
    ...(twin ? Object.fromEntries(TWIN_FIELDS.map((k) => [k, twin[k]])) : {}) } });
}

/* ---------------------------------------------------------------- sheet */
export function openSheet(sheet: Sheet) { closePop(); set({ sheet }); }
export function closeSheet() { closePop(); if (S().sheet) set({ sheet: null }); }

export async function openAlbum(id: string, track?: string) {
  const album = await api<AlbumDetail>('GET', `/albums/${id}`);
  set({ album }); openSheet({ type: 'album', src: 'device', id, sub: track ? { track } : null });
}
export async function openTrayAlbum(id: string) {
  const album = await api<AlbumDetail>('GET', `/tray/${id}`);
  set({ album }); openSheet({ type: 'album', src: 'tray', id });
}
export async function openSettings() {
  const [settings, backups] = await Promise.all([api<Settings>('GET', '/settings'), api<Backup[]>('GET', '/backups')]);
  set({ settings, backups }); openSheet({ type: 'settings' });
}

/* The open album follows changes made elsewhere, unless it is being edited right now. */
async function refreshOpenAlbum() {
  const sh = S().sheet;
  if (sh?.type !== 'album' || sh.sub === 'art' || S().pop) return;
  if (document.querySelector('.sheet')?.contains(document.activeElement) && document.activeElement?.tagName === 'INPUT') return;
  const r = await fetch(sh.src === 'tray' ? `/api/tray/${sh.id}` : `/api/albums/${sh.id}`);
  const now = S().sheet;
  if (now?.type !== 'album' || now.id !== sh.id) return;
  if (!r.ok) return closeSheet();
  set({ album: await r.json() });
}

/* ---------------------------------------------------------------- device actions */
export async function mount(d: Device) { await api('POST', `/devices/${d.id}/mount`); syncState(); }
export async function unmount(d: Device) {
  await api('POST', `/devices/${d.id}/unmount`);
  // Every volume of the body is unmounted by now, so the message is about the body.
  toast(`${d.slots > 1 ? d.model || d.nickname : d.nickname} を抜いて大丈夫です`); syncState();
}

export function applyTheme(t: string) {
  if (t === 'light' || t === 'dark') document.documentElement.dataset.theme = t;
  else delete document.documentElement.dataset.theme;
}
