/* Files in: drag and drop anywhere, or the pickers. Everything lands in the tray
   first, because that is where it gets looked at (DESIGN.md §11). */
import { S, set, setView, syncState, toast } from './store';
import type { Upload } from './lib/types';

type Picked = [File, string][];

let dragDepth = 0;
export const isFiles = (e: DragEvent) => [...(e.dataTransfer?.types || [])].includes('Files');

export function installDrop() {
  const enter = (e: DragEvent) => { if (!isFiles(e)) return; dragDepth++; document.body.classList.add('dragging'); };
  const leave = (e: DragEvent) => { if (!isFiles(e)) return; if (--dragDepth <= 0) { dragDepth = 0; document.body.classList.remove('dragging'); } };
  const over = (e: DragEvent) => { if (isFiles(e)) e.preventDefault(); };
  const drop = async (e: DragEvent) => {
    if (!isFiles(e)) return;
    e.preventDefault(); dragDepth = 0; document.body.classList.remove('dragging');
    upload(await filesFromDrop(e.dataTransfer!));
  };
  window.addEventListener('dragenter', enter);
  window.addEventListener('dragleave', leave);
  window.addEventListener('dragover', over);
  window.addEventListener('drop', drop);
  return () => {
    window.removeEventListener('dragenter', enter); window.removeEventListener('dragleave', leave);
    window.removeEventListener('dragover', over); window.removeEventListener('drop', drop);
  };
}

async function filesFromDrop(dt: DataTransfer): Promise<Picked> {
  const out: Picked = [];
  const walk = (entry: FileSystemEntry, path: string): Promise<void> => new Promise((res) => {
    if (entry.isFile) (entry as FileSystemFileEntry).file((f) => { out.push([f, path + f.name]); res(); }, () => res());
    else if (entry.isDirectory) {
      const r = (entry as FileSystemDirectoryEntry).createReader(); const all: FileSystemEntry[] = [];
      const read = () => r.readEntries(async (ents) => {
        if (!ents.length) { for (const en of all) await walk(en, `${path}${entry.name}/`); res(); }
        else { all.push(...ents); read(); }
      }, () => res());
      read();
    } else res();
  });
  const entries = [...dt.items].map((i) => i.webkitGetAsEntry?.()).filter(Boolean) as FileSystemEntry[];
  if (entries.length) for (const en of entries) await walk(en, '');
  else for (const f of dt.files) out.push([f, f.name]);
  return out;
}

function picker(accept: string, cb: (files: FileList) => void, folder = false) {
  const p = document.createElement('input');
  p.type = 'file';
  p.accept = accept;
  p.multiple = !accept.startsWith('image');
  if (folder) p.setAttribute('webkitdirectory', '');
  p.onchange = () => { if (p.files) cb(p.files); };
  p.click();
}

export function pickFiles(folder = false) {
  picker('audio/*,.flac,.wav,.aif,.aiff,.dsf,.dff,.ape,.wv,.opus,.m4a,image/*',
    (fl) => upload([...fl].map((f) => [f, f.webkitRelativePath || f.name])), folder);
}

export function pickArt(cb: (f: File) => void) {
  picker('image/*', (fl) => { if (fl[0]) cb(fl[0]); });
}

/** Accept an image dropped on `el`. Returns the cleanup (React 19 ref callbacks run it). */
export function dropImage(el: HTMLElement, cb: (f: File) => void) {
  const over = (e: DragEvent) => { if (isFiles(e)) { e.preventDefault(); e.stopPropagation(); el.classList.add('drop'); } };
  const leave = () => el.classList.remove('drop');
  const drop = (e: DragEvent) => {
    el.classList.remove('drop');
    const f = [...(e.dataTransfer?.files || [])].find((x) => x.type.startsWith('image/'));
    if (!f) return;
    e.preventDefault(); e.stopPropagation(); dragDepth = 0; document.body.classList.remove('dragging');
    cb(f);
  };
  el.addEventListener('dragover', over); el.addEventListener('dragleave', leave); el.addEventListener('drop', drop);
  return () => { el.removeEventListener('dragover', over); el.removeEventListener('dragleave', leave); el.removeEventListener('drop', drop); };
}

export function upload(files: Picked) {
  if (!files.length) return;
  const fd = new FormData();
  for (const [f, path] of files) { fd.append('files', f, f.name); fd.append('paths', path); }
  const first = files[0][1];
  const id = Math.random().toString(36).slice(2);
  const u: Upload = { id, name: first.includes('/') ? first.split('/')[0] : first, count: files.filter(([f]) => !f.type.startsWith('image/')).length,
    bytes: files.reduce((s, [f]) => s + f.size, 0), progress: 0 };
  set({ uploads: [...S().uploads, u] });
  if (S().view !== 'tray') setView('tray');
  const update = (p: number) => set({ uploads: S().uploads.map((x) => (x.id === id ? { ...x, progress: p } : x)) });
  const remove = () => set({ uploads: S().uploads.filter((x) => x.id !== id) });
  const xhr = new XMLHttpRequest();
  xhr.open('POST', '/api/upload');
  xhr.upload.onprogress = (e) => { if (e.lengthComputable) update((e.loaded / e.total) * 0.95); };
  xhr.onload = async () => {
    remove();
    if (xhr.status !== 200) { toast(xhr.statusText || 'upload failed', true); return; }
    if (!JSON.parse(xhr.responseText).albums.length) toast('音声ファイルがありません', true);
    set({ rev: -1 }); await syncState();
  };
  xhr.onerror = () => { remove(); toast('upload failed', true); };
  xhr.send(fd);
}
