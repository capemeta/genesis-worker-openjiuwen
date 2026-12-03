/**
 * Typed REST client for /api/genesis/library/* endpoints.
 */

import type { LocalFilePick } from '../../features/workspace/localFilePicker';

export type LibrarySource = 'library' | 'artifact';
export type LibraryOrigin = 'all' | 'library' | 'task' | 'colleague';
export type LibraryViewMode = 'folder' | 'recent' | 'favorites' | 'artifacts' | 'trash';
export type LibraryCategory = 'all' | 'document' | 'sheet_slide' | 'media_web' | 'code' | 'other';
export type EditableLibraryCategory = Exclude<LibraryCategory, 'all'>;
export type CategoryCounts = Record<LibraryCategory, number>;
export type ArtifactRole = 'deliverable' | 'intermediate';

export interface LibraryFolderNode {
  name: string;
  path: string;
  item_count: number;
  children: LibraryFolderNode[];
}

export interface LibraryStats {
  total_files: number;
  total_bytes: number;
  favorites_count: number;
  trash_count: number;
}

export interface LibraryTreeResponse {
  library_root: string;
  folders: LibraryFolderNode[];
  stats: LibraryStats;
}

export interface LibraryItem {
  key: string;
  source: LibrarySource;
  origin?: 'library' | 'task' | 'colleague';
  artifact_role?: ArtifactRole;
  name: string;
  path: string;
  abs_path: string;
  parent_path?: string;
  is_dir: boolean;
  size: number;
  mtime_ms: number;
  ctime_ms?: number;
  accessed_at?: number;
  file_type: string;
  category: string;
  category_custom?: boolean;
  mime_type: string;
  editable: boolean;
  is_favorite: boolean;
  child_count?: number | null;
  source_session_id?: string | null;
  source_session_title?: string | null;
  project_name?: string | null;
  archived_rel_path?: string | null;
}

export interface TrashItem {
  trash_id: string;
  original_path: string;
  name: string;
  is_dir: boolean;
  size: number;
  file_type: string;
  category: string;
  deleted_at: number;
}

export interface ArtifactGroup {
  session_id: string;
  title: string;
  project_name?: string | null;
  mode?: string | null;
  updated_at: number;
  deliverable_count?: number;
  intermediate_count?: number;
  items: LibraryItem[];
  intermediate_items?: LibraryItem[];
}

export interface ArtifactsResponse {
  total_count: number;
  deliverable_count?: number;
  intermediate_count?: number;
  filtered_count: number;
  groups: ArtifactGroup[];
  items: LibraryItem[];
  category_counts?: CategoryCounts;
}

export interface TextContentResponse {
  name: string;
  size: number;
  mtime_ms: number;
  content: string;
  editable: boolean;
}

export interface PrepareAttachResponse {
  mode: 'files' | 'folder_context';
  folder_name?: string;
  folder_abs_path?: string;
  file_count: number;
  picks: LocalFilePick[];
  context_text: string;
}

export interface ColleagueSummary {
  id: string;
  namespace_id: string;
  name: string;
  description: string;
  category: string;
  avatar_hue: number;
  enabled: boolean;
  channels: string[];
}

export interface ColleagueArtifactItem extends LibraryItem {
  colleague_id: string;
  colleague_name: string;
  colleague_avatar_hue: number;
  channel: string;
  channel_label: string;
  flow: 'output' | 'imports';
}

export interface ColleagueGroup {
  colleague_id: string;
  colleague_name: string;
  avatar_hue: number;
  channels: string[];
  updated_at: number;
  items: ColleagueArtifactItem[];
}

export interface ChannelGroup {
  channel: string;
  channel_label: string;
  updated_at: number;
  items: ColleagueArtifactItem[];
}

export interface ColleagueArtifactsResponse {
  total_count: number;
  filtered_count: number;
  colleagues: ColleagueSummary[];
  by_colleague: ColleagueGroup[];
  by_channel: ChannelGroup[];
  items: ColleagueArtifactItem[];
  category_counts?: CategoryCounts;
}

export interface DispatchColleagueResponse {
  colleague_id: string;
  colleague_name: string;
  files: Array<{ name: string; workspace_path: string }>;
  prompt_text: string;
}

const API_BASE = '/api/genesis/library';

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    credentials: 'same-origin',
    ...init,
    headers: {
      ...(init?.body && typeof init.body === 'string' ? { 'Content-Type': 'application/json' } : {}),
      ...(init?.headers || {}),
    },
  });
  const data = (await response.json().catch(() => ({}))) as Record<string, unknown>;
  if (!response.ok) {
    const message = typeof data.error === 'string' ? data.error : `HTTP ${response.status}`;
    throw new Error(message);
  }
  return data as T;
}

export function buildRawFileUrl(source: LibrarySource, path: string, download = false): string {
  const params = new URLSearchParams({ source, path });
  if (download) params.set('download', '1');
  return `${API_BASE}/raw?${params.toString()}`;
}

export function fetchLibraryTree(): Promise<LibraryTreeResponse> {
  return requestJson<LibraryTreeResponse>(`${API_BASE}/tree`);
}

export function fetchLibraryList(params: {
  path?: string;
  view?: 'folder' | 'recent' | 'favorites' | 'trash';
  q?: string;
  category?: LibraryCategory;
  origin?: LibraryOrigin;
}): Promise<{ view: string; path: string; items: LibraryItem[] | TrashItem[]; category_counts?: CategoryCounts }> {
  const qs = new URLSearchParams();
  if (params.path) qs.set('path', params.path);
  if (params.view) qs.set('view', params.view);
  if (params.q) qs.set('q', params.q);
  if (params.category && params.category !== 'all') qs.set('category', params.category);
  if (params.origin && params.origin !== 'all') qs.set('origin', params.origin);
  return requestJson(`${API_BASE}/list?${qs.toString()}`);
}

export function fetchTaskArtifacts(params: {
  q?: string;
  category?: LibraryCategory;
  favoritesOnly?: boolean;
  includeIntermediate?: boolean;
}): Promise<ArtifactsResponse> {
  const qs = new URLSearchParams();
  if (params.q) qs.set('q', params.q);
  if (params.category && params.category !== 'all') qs.set('category', params.category);
  if (params.favoritesOnly) qs.set('favorites_only', '1');
  if (params.includeIntermediate) qs.set('include_intermediate', '1');
  return requestJson<ArtifactsResponse>(`${API_BASE}/artifacts?${qs.toString()}`);
}

export function createLibraryFolder(parentPath: string, name: string): Promise<{ item: LibraryItem }> {
  return requestJson(`${API_BASE}/folders`, {
    method: 'POST',
    body: JSON.stringify({ parent_path: parentPath, name }),
  });
}

export function createLibraryTextFile(
  parentPath: string,
  name: string,
  content = '',
): Promise<{ item: LibraryItem }> {
  return requestJson(`${API_BASE}/files/create`, {
    method: 'POST',
    body: JSON.stringify({ parent_path: parentPath, name, content }),
  });
}

export async function uploadLibraryFile(
  parentPath: string,
  file: File,
  category?: LibraryCategory,
): Promise<{ item: LibraryItem }> {
  const qs = new URLSearchParams();
  if (parentPath) qs.set('parent_path', parentPath);
  if (category && category !== 'all') qs.set('category', category);
  const queryStr = qs.toString();
  const url = queryStr ? `${API_BASE}/upload?${queryStr}` : `${API_BASE}/upload`;
  const response = await fetch(url, {
    method: 'POST',
    credentials: 'same-origin',
    headers: {
      'X-File-Name': encodeURIComponent(file.name),
      'Content-Type': file.type || 'application/octet-stream',
    },
    body: file,
  });
  const data = (await response.json().catch(() => ({}))) as Record<string, unknown>;
  if (!response.ok) {
    throw new Error(typeof data.error === 'string' ? data.error : `Upload failed (${response.status})`);
  }
  return data as { item: LibraryItem };
}

export function setLibraryItemCategory(
  key: string,
  category: EditableLibraryCategory | null,
): Promise<{ key: string; category: string | null; category_custom: boolean }> {
  return requestJson(`${API_BASE}/category`, {
    method: 'PATCH',
    body: JSON.stringify({ key, category }),
  });
}

export function renameLibraryEntry(path: string, newName: string): Promise<{ item: LibraryItem }> {
  return requestJson(`${API_BASE}/rename`, {
    method: 'PATCH',
    body: JSON.stringify({ path, new_name: newName }),
  });
}

export function moveLibraryEntries(paths: string[], targetDir: string): Promise<{ items: LibraryItem[] }> {
  return requestJson(`${API_BASE}/move`, {
    method: 'POST',
    body: JSON.stringify({ paths, target_dir: targetDir }),
  });
}

export function trashLibraryEntries(paths: string[]): Promise<{ trashed: TrashItem[] }> {
  return requestJson(`${API_BASE}/trash`, {
    method: 'POST',
    body: JSON.stringify({ paths }),
  });
}

export function restoreLibraryTrash(trashIds: string[]): Promise<{ items: LibraryItem[] }> {
  return requestJson(`${API_BASE}/trash/restore`, {
    method: 'POST',
    body: JSON.stringify({ trash_ids: trashIds }),
  });
}

export function purgeLibraryTrash(trashId?: string): Promise<{ removed: number }> {
  const qs = trashId ? `?id=${encodeURIComponent(trashId)}` : '';
  return requestJson(`${API_BASE}/trash${qs}`, { method: 'DELETE' });
}

export function toggleLibraryFavorite(item: {
  key: string;
  favorite: boolean;
  source: LibrarySource;
  path: string;
  name: string;
  session_id?: string | null;
  session_title?: string | null;
}): Promise<{ key: string; is_favorite: boolean }> {
  return requestJson(`${API_BASE}/favorite`, {
    method: 'POST',
    body: JSON.stringify(item),
  });
}

export function recordLibraryRecent(item: {
  key: string;
  source: LibrarySource;
  path: string;
  name: string;
  session_id?: string | null;
  session_title?: string | null;
}): Promise<{ ok: boolean }> {
  return requestJson(`${API_BASE}/recent`, {
    method: 'POST',
    body: JSON.stringify(item),
  });
}

export function archiveTaskArtifact(params: {
  sourcePath: string;
  targetDir: string;
  sessionId?: string | null;
  sessionTitle?: string | null;
}): Promise<{ item: LibraryItem }> {
  return requestJson(`${API_BASE}/archive-artifact`, {
    method: 'POST',
    body: JSON.stringify({
      source_path: params.sourcePath,
      target_dir: params.targetDir,
      session_id: params.sessionId || '',
      session_title: params.sessionTitle || '',
    }),
  });
}

export function fetchLibraryTextContent(source: LibrarySource, path: string): Promise<TextContentResponse> {
  const qs = new URLSearchParams({ source, path });
  return requestJson<TextContentResponse>(`${API_BASE}/content?${qs.toString()}`);
}

export function saveLibraryTextContent(path: string, content: string): Promise<{ item: LibraryItem }> {
  return requestJson(`${API_BASE}/content`, {
    method: 'POST',
    body: JSON.stringify({ path, content }),
  });
}

export function prepareLibraryAttachments(payload: {
  items?: Array<{
    source: LibrarySource;
    path: string;
    session_id?: string | null;
    session_title?: string | null;
  }>;
  folder_path?: string;
}): Promise<PrepareAttachResponse> {
  return requestJson<PrepareAttachResponse>(`${API_BASE}/prepare-attach`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function revealLibraryEntry(source: LibrarySource, path: string): Promise<{ ok: boolean }> {
  return requestJson(`${API_BASE}/reveal`, {
    method: 'POST',
    body: JSON.stringify({ source, path }),
  });
}

export function fetchLibraryColleagues(): Promise<{ colleagues: ColleagueSummary[] }> {
  return requestJson(`${API_BASE}/colleagues`);
}

export function fetchColleagueArtifacts(params: {
  colleagueId?: string;
  channel?: string;
  flow?: 'output' | 'imports' | 'all';
  category?: LibraryCategory;
  q?: string;
  favoritesOnly?: boolean;
}): Promise<ColleagueArtifactsResponse> {
  const qs = new URLSearchParams();
  if (params.colleagueId) qs.set('colleague_id', params.colleagueId);
  if (params.channel && params.channel !== 'all') qs.set('channel', params.channel);
  if (params.flow) qs.set('flow', params.flow);
  if (params.category && params.category !== 'all') qs.set('category', params.category);
  if (params.q) qs.set('q', params.q);
  if (params.favoritesOnly) qs.set('favorites_only', '1');
  const queryStr = qs.toString();
  return requestJson<ColleagueArtifactsResponse>(
    queryStr ? `${API_BASE}/colleague-artifacts?${queryStr}` : `${API_BASE}/colleague-artifacts`,
  );
}

export function dispatchFilesToColleague(payload: {
  colleagueId: string;
  items?: Array<{ source: LibrarySource; path: string }>;
  folderPath?: string;
  instruction?: string;
}): Promise<DispatchColleagueResponse> {
  return requestJson<DispatchColleagueResponse>(`${API_BASE}/dispatch-colleague`, {
    method: 'POST',
    body: JSON.stringify({
      colleague_id: payload.colleagueId,
      ...(payload.items ? { items: payload.items } : {}),
      ...(payload.folderPath !== undefined ? { folder_path: payload.folderPath } : {}),
      instruction: payload.instruction || '',
    }),
  });
}

export function openLibraryEntry(source: LibrarySource, path: string): Promise<{ ok: boolean }> {
  return requestJson(`${API_BASE}/open`, {
    method: 'POST',
    body: JSON.stringify({ source, path }),
  });
}

export function formatFileSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  let value = bytes;
  let idx = 0;
  while (value >= 1024 && idx < units.length - 1) {
    value /= 1024;
    idx += 1;
  }
  return `${value >= 10 || idx === 0 ? value.toFixed(0) : value.toFixed(1)} ${units[idx]}`;
}

export function formatRelativeTime(ms: number | undefined, lang?: string): string {
  if (!ms || !Number.isFinite(ms)) return '—';
  const isEn = Boolean(lang && lang.toLowerCase().startsWith('en'));
  const diffSec = Math.max(0, Math.floor((Date.now() - ms) / 1000));
  if (diffSec < 60) return isEn ? 'Just now' : '刚刚';
  if (diffSec < 3600) {
    const mins = Math.floor(diffSec / 60);
    return isEn ? `${mins}m ago` : `${mins} 分钟前`;
  }
  if (diffSec < 86400) {
    const hrs = Math.floor(diffSec / 3600);
    return isEn ? `${hrs}h ago` : `${hrs} 小时前`;
  }
  const days = Math.floor(diffSec / 86400);
  if (days < 7) return isEn ? `${days}d ago` : `${days} 天前`;
  try {
    const d = new Date(ms);
    const pad = (n: number) => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  } catch {
    return '—';
  }
}
