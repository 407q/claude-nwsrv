// Shapes of what the API returns (see app/main.py). Only the fields the UI reads.

export interface Usage { total: number; used: number; free: number }

export interface Device {
  id: string | null;
  key: string | null;
  registered: boolean;
  connected: boolean;
  mounted: boolean;
  nickname: string;
  vendor: string;
  model: string;
  label: string;
  fstype: string;
  size: number;
  /** Which body it is in, and which of that body's volumes it is: 0 the internal memory, then the slots. */
  unit: string | null;
  lun: number;
  slots: number;
  /** Tracks without a ReplayGain value. */
  unmeasured: number;
  color: number;
  usage: Usage | null;
  likely_dap?: boolean;
  album_count: number;
  track_count: number;
  scanned_at: number | null;
  last_seen: number | null;
  automount: boolean;
  default_format: string;
  convert_uploads: boolean;
  music_root: string;
  path_template: string;
  playlist_dir: string;
  playlist_sep: string;
  playlist_ext: string;
  playlist_enc: string;
  playlist_paths: string;
  playable: Playable;
  backup_music: boolean;
}

/** 0 = no limit. */
export interface Limit { rate: number; bits: number }
/** Formats a DAP plays, with their limits. One that is missing does not play. */
export type Playable = Record<string, Limit>;

/** Device settings that the setup page and the device sheet both edit. */
export type DeviceConfig = Pick<Device, 'default_format' | 'convert_uploads' | 'playable' | 'music_root'
  | 'path_template' | 'playlist_dir' | 'playlist_sep' | 'playlist_ext' | 'playlist_enc' | 'playlist_paths'>;

export interface Job {
  id: string;
  kind: 'measure' | 'scan' | 'transfer' | 'write' | 'rip' | 'convert' | 'reorganize' | string;
  lane: string;
  state: 'queued' | 'running' | 'done' | 'error';
  progress: number;
  detail: string;
  error: string;
  title?: string;
  device_id?: string;
  source_id?: string;
  stage_id?: string;
  track?: number;
  finished?: number;
  /** Stopped on request: over, but not done. */
  cancelled?: boolean;
}

export interface CdRelease {
  title: string; artist: string; year: string; genre: string;
  disc: number; discs: number; country: string; release_id: string;
  art: string; art_full: string;
  tracks: { title: string; artist: string }[];
}

export interface CdStatus {
  state: 'none' | 'open' | 'empty' | 'loading' | 'disc' | 'unreadable';
  drive?: boolean;
  busy?: boolean;
  /** An eject is reserved for when the rip in progress ends. */
  eject_after?: boolean;
  discid?: string;
  reason?: string;
  detail?: string;
  tracks?: { duration: number }[];
  releases?: CdRelease[] | null;
}

export interface Album {
  id: string;
  device_id?: string;
  title: string;
  albumartist: string;
  display_artist: string;
  artists?: string[];
  compilation?: boolean;
  year: string;
  genre: string;
  art: string;
  track_count: number;
  duration: number;
  codecs?: string;
  updated_at?: number;
}

export interface Track {
  id: string;
  album_id: string;
  disc: number;
  track: number;
  title: string;
  artist: string;
  composer: string;
  duration: number;
  codec: string;
  sample_rate: number;
  bits: number;
  channels?: number;
  bitrate?: number;
  size?: number;
  gain?: number | null;
  album_gain?: number | null;
  art: string;
  path?: string;
  name?: string;
  format?: string;
  album?: string;
  albumartist?: string;
  album_art?: string;
  genre?: string;
  year?: string;
  playlists?: { id: string; name: string }[];
}

export interface AlbumDetail extends Album {
  tracks: Track[];
  format?: string;
  source?: string;
  size?: number;
}

export interface TrayAlbum extends AlbumDetail {
  source: string;
  format: string;
  size: number;
  /** What its files will be written as on the current DAP ("keep": as they are). */
  plan?: string[];
}

export interface PlaylistSummary {
  id: string; name: string; path: string; count: number; duration: number; missing: number; arts: string[];
}

export interface PlaylistItem {
  pos: number; raw: string; track_id: string | null; title: string; artist: string; duration: number;
  art: string; album_id: string; album: string; albumartist: string; album_art: string;
}

export interface Playlist extends PlaylistSummary { items: PlaylistItem[] }

export interface Settings {
  theme: 'auto' | 'light' | 'dark';
  online: boolean;
  mb_contact: string;
  cd_eject: boolean;
  flac_level: number;
  measure: boolean;
  default_root: string;
  default_template: string;
  default_playlist_dir: string;
  compilation_label: 'various' | 'names';
  backup_interval: 'off' | 'daily' | 'weekly';
  backup_keep: number;
  backup_music: boolean;
  backup_art: boolean;
  backup_level: 'fast' | 'normal' | 'max';
  _info: { data_dir: string; free: number; tray_bytes: number; cd_drive: boolean; version: string; art_bytes: number; music_bytes: number;
    music_by_device: Record<string, number>;
    backup_dir: string; backup_free: number };
}

export interface FormatInfo { label: string; lossless: boolean; q: string[]; default: string; encode: boolean; rates: number[]; bits: number[] }
export type Formats = Record<string, FormatInfo>;

export interface Backup {
  name: string;
  size: number;
  created: number;
  kind: 'manual' | 'auto' | 'restore';
  art: number;
  music: number;
  valid: boolean;
  devices: { id: string; nickname: string; color: number; albums: number; tracks: number; playlists: number;
    folder: string | null; files: number; bytes: number }[];
}

export interface ArtResult { thumb: string; full: string; title: string; artist: string; year: string; source: string }

export interface Upload { id: string; name: string; count: number; bytes: number; progress: number }
