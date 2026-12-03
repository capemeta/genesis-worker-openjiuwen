export interface GenesisSkillErrorInfo {
  code: string;
  message: string;
  hint?: string;
  detail?: Record<string, unknown>;
  recoverable?: boolean;
}

export interface GenesisSkillRuntimeRequirements {
  content_kind: 'prompt_template' | 'with_scripts';
  supported_os: string[];
}

export type GenesisSkillLocalStatus =
  | 'not_installed'
  | 'installed'
  | 'update_available'
  | 'conflict'
  | 'conflict_foreign_org'
  | 'unsupported';

export interface GenesisOrgSkillItem {
  resource_id: string;
  catalog_key: string;
  name: string;
  description: string;
  category: string;
  tags: string[];
  origin_type: string;
  version_id: string;
  version_number: number;
  version_label: string;
  digest_algorithm: 'sha256';
  checksum_sha256: string;
  size_bytes?: number | null;
  target_runtimes: string[];
  runtime_requirements: GenesisSkillRuntimeRequirements;
  availability_status: 'active' | 'deprecated' | 'revoked';
  installable: boolean;
  unsupported_reason?: string | null;
  updated_at: string;
  local_status?: GenesisSkillLocalStatus;
  installed_version_label?: string | null;
  local_name?: string | null;
  conflict_org_name?: string | null;
}

export interface GenesisOrgSkillDetail extends GenesisOrgSkillItem {
  org_id: string;
  org_name: string;
  readme_markdown: string;
  change_summary?: string | null;
  file_manifest: Array<{ path: string; size: number }>;
}

export interface GenesisOrgSkillsCatalogResponse {
  authenticated: boolean;
  distribution_enabled: boolean;
  org_id: string;
  org_name: string;
  items: GenesisOrgSkillItem[];
  total: number;
  synced_at: number | null;
  error: GenesisSkillErrorInfo | null;
}

export interface GenesisInstalledSkillStatus {
  local_name: string;
  corrupt: boolean;
  source: string;
  org_id?: string;
  org_name?: string;
  resource_id?: string;
  catalog_key?: string;
  display_name?: string;
  version_id?: string;
  version_number?: number;
  version_label?: string;
  artifact_sha256?: string;
  content_kind?: string;
  installed_at?: string;
  status: 'pending_verify' | 'allowed' | 'blocked';
  reason_code?: string | null;
  availability_status?: string | null;
  latest_version?: {
    version_id: string;
    version_label: string;
    checksum_sha256: string;
    update_available: boolean;
  } | null;
}

export interface GenesisInstalledSkillsStatusResponse {
  authenticated: boolean;
  verified_at: number | null;
  skills: Record<string, GenesisInstalledSkillStatus>;
}

export interface GenesisInstallSkillResponse {
  success: boolean;
  action: 'installed' | 'upgraded' | 'reused';
  local_name: string;
  resource_id: string;
  version_id: string;
  version_label: string;
}

export interface GenesisForkLocalResponse {
  success: boolean;
  source_name: string;
  target_name: string;
  source: 'local';
}

export class GenesisSkillsApiError extends Error {
  info: GenesisSkillErrorInfo;
  status: number;

  constructor(info: GenesisSkillErrorInfo, status: number) {
    super(info.message);
    this.name = 'GenesisSkillsApiError';
    this.info = info;
    this.status = status;
  }
}

async function parseJsonSafe(resp: Response): Promise<Record<string, unknown>> {
  try {
    const raw = await resp.json();
    return raw && typeof raw === 'object' ? (raw as Record<string, unknown>) : {};
  } catch {
    return {};
  }
}

function extractErrorInfo(payload: Record<string, unknown>, fallback: string): GenesisSkillErrorInfo {
  const err = payload.error;
  if (err && typeof err === 'object') {
    const rec = err as Record<string, unknown>;
    return {
      code: String(rec.code || 'UNKNOWN_ERROR'),
      message: String(rec.message || fallback),
      hint: typeof rec.hint === 'string' ? rec.hint : undefined,
      detail: rec.detail && typeof rec.detail === 'object' ? (rec.detail as Record<string, unknown>) : undefined,
      recoverable: rec.recoverable !== false,
    };
  }
  return { code: 'UNKNOWN_ERROR', message: fallback, recoverable: true };
}

export async function fetchGenesisSkillsCatalog(options?: {
  keyword?: string;
  category?: string;
  forceRefresh?: boolean;
}): Promise<GenesisOrgSkillsCatalogResponse> {
  const params = new URLSearchParams();
  if (options?.keyword?.trim()) params.set('keyword', options.keyword.trim());
  if (options?.category?.trim()) params.set('category', options.category.trim());
  if (options?.forceRefresh) params.set('force_refresh', 'true');
  const qs = params.toString();
  const resp = await fetch(`/api/genesis/skills/catalog${qs ? `?${qs}` : ''}`, {
    method: 'GET',
    headers: { Accept: 'application/json' },
  });
  const payload = await parseJsonSafe(resp);
  if (!resp.ok) {
    return {
      authenticated: resp.status !== 401,
      distribution_enabled: false,
      org_id: '',
      org_name: '',
      items: [],
      total: 0,
      synced_at: null,
      error: extractErrorInfo(payload, '获取组织技能目录失败'),
    };
  }
  return {
    authenticated: Boolean(payload.authenticated),
    distribution_enabled: payload.distribution_enabled !== false,
    org_id: String(payload.org_id || ''),
    org_name: String(payload.org_name || ''),
    items: Array.isArray(payload.items) ? (payload.items as GenesisOrgSkillItem[]) : [],
    total: Number(payload.total || 0),
    synced_at: typeof payload.synced_at === 'number' ? payload.synced_at : null,
    error: (payload.error as GenesisSkillErrorInfo | null) ?? null,
  };
}

export async function fetchGenesisSkillDetail(resourceId: string): Promise<GenesisOrgSkillDetail> {
  const resp = await fetch(`/api/genesis/skills/catalog/${encodeURIComponent(resourceId)}`, {
    method: 'GET',
    headers: { Accept: 'application/json' },
  });
  const payload = await parseJsonSafe(resp);
  if (!resp.ok) {
    throw new GenesisSkillsApiError(extractErrorInfo(payload, '获取组织技能详情失败'), resp.status);
  }
  return payload as unknown as GenesisOrgSkillDetail;
}

export async function installGenesisOrgSkill(
  resourceId: string,
  versionId: string,
): Promise<GenesisInstallSkillResponse> {
  const resp = await fetch('/api/genesis/skills/install', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify({ resource_id: resourceId, version_id: versionId }),
  });
  const payload = await parseJsonSafe(resp);
  if (!resp.ok) {
    throw new GenesisSkillsApiError(extractErrorInfo(payload, '安装组织技能失败'), resp.status);
  }
  return payload as unknown as GenesisInstallSkillResponse;
}

export async function fetchGenesisInstalledSkillsStatus(): Promise<GenesisInstalledSkillsStatusResponse> {
  const resp = await fetch('/api/genesis/skills/installed-status', {
    method: 'GET',
    headers: { Accept: 'application/json' },
  });
  const payload = await parseJsonSafe(resp);
  if (!resp.ok) {
    return { authenticated: false, verified_at: null, skills: {} };
  }
  return {
    authenticated: Boolean(payload.authenticated),
    verified_at: typeof payload.verified_at === 'number' ? payload.verified_at : null,
    skills:
      payload.skills && typeof payload.skills === 'object'
        ? (payload.skills as Record<string, GenesisInstalledSkillStatus>)
        : {},
  };
}

export async function verifyGenesisInstalledSkills(): Promise<GenesisInstalledSkillsStatusResponse> {
  const resp = await fetch('/api/genesis/skills/verify', {
    method: 'POST',
    headers: { Accept: 'application/json' },
  });
  const payload = await parseJsonSafe(resp);
  if (!resp.ok) {
    throw new GenesisSkillsApiError(extractErrorInfo(payload, '在线复核组织技能状态失败'), resp.status);
  }
  return {
    authenticated: Boolean(payload.authenticated),
    verified_at: typeof payload.verified_at === 'number' ? payload.verified_at : null,
    skills:
      payload.skills && typeof payload.skills === 'object'
        ? (payload.skills as Record<string, GenesisInstalledSkillStatus>)
        : {},
  };
}

export async function forkGenesisSkillToLocal(
  localName: string,
  targetName: string,
): Promise<GenesisForkLocalResponse> {
  const resp = await fetch(`/api/genesis/skills/${encodeURIComponent(localName)}/fork-local`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify({ target_name: targetName }),
  });
  const payload = await parseJsonSafe(resp);
  if (!resp.ok) {
    throw new GenesisSkillsApiError(extractErrorInfo(payload, '另存为个人技能失败'), resp.status);
  }
  return payload as unknown as GenesisForkLocalResponse;
}

export function formatGenesisBlockedReason(reasonCode?: string | null): string {
  switch (reasonCode) {
    case 'NOT_AUTHENTICATED':
      return '未登录启元 AI';
    case 'AUTH_CONTEXT_MISMATCH':
    case 'ORG_MISMATCH':
      return '账号或组织不匹配';
    case 'LOCAL_TAMPERED':
      return '本地文件已被修改';
    case 'PROVENANCE_CORRUPT':
      return '溯源信息损坏';
    case 'OFFLINE_UNVERIFIED':
      return '离线暂不可用';
    case 'AUTH_EXPIRED':
      return '登录已过期';
    case 'SKILL_SCOPE_MISSING':
      return '需重新登录开通技能权限';
    case 'VERSION_REVOKED':
      return '组织已撤回该版本';
    case 'TARGET_NOT_SUPPORTED':
      return '组织已关闭桌面端适用权限';
    case 'SKILL_DISABLED':
      return '组织已停用该技能';
    case 'UNAUTHORIZED':
      return '已失去使用授权';
    case 'DISTRIBUTION_DISABLED':
      return '组织已关闭技能分发';
    case 'CHECKSUM_MISMATCH':
      return '技能包摘要不匹配';
    case 'NOT_FOUND':
      return '组织中已移除该版本';
    default:
      return '当前新任务不可用';
  }
}
