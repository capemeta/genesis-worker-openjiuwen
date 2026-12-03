export type CuratedSkillLocalStatus = 'not_installed' | 'installed' | 'update_available';

export interface CuratedSkillItem {
  id: string;
  name: string;
  display_name: string;
  display_name_en: string;
  description: string;
  description_en: string;
  version: string;
  category: string;
  categories: string[];
  tags: string[];
  author: string;
  source: 'curated_local';
  local_status: CuratedSkillLocalStatus;
  installed_version: string | null;
}

export interface CuratedSkillDetail extends CuratedSkillItem {
  file_count: number;
  skill_markdown: string;
  readme_markdown: string;
}

export interface CuratedSkillsCatalogResponse {
  source: 'curated_local';
  items: CuratedSkillItem[];
  total: number;
}

export interface CuratedSkillInstallResponse {
  success: boolean;
  action: 'installed' | 'upgraded';
  skill_id: string;
  version: string;
  item: CuratedSkillItem;
}

export class CuratedSkillsApiError extends Error {
  readonly code: string;
  readonly status: number;

  constructor(code: string, message: string, status: number) {
    super(message);
    this.name = 'CuratedSkillsApiError';
    this.code = code;
    this.status = status;
  }
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    credentials: 'same-origin',
    ...init,
    headers: {
      Accept: 'application/json',
      ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
      ...(init?.headers || {}),
    },
  });

  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  if (!response.ok) {
    const errObj =
      payload && typeof payload === 'object' && 'error' in payload
        ? (payload as { error?: { code?: string; message?: string } }).error
        : undefined;
    throw new CuratedSkillsApiError(
      errObj?.code || `HTTP_${response.status}`,
      errObj?.message || response.statusText || 'Request failed',
      response.status,
    );
  }

  return payload as T;
}

export async function fetchCuratedSkillsCatalog(): Promise<CuratedSkillsCatalogResponse> {
  return requestJson<CuratedSkillsCatalogResponse>('/api/genesis/skills/curated/catalog');
}

export async function fetchCuratedSkillDetail(skillId: string): Promise<CuratedSkillDetail> {
  return requestJson<CuratedSkillDetail>(`/api/genesis/skills/curated/${encodeURIComponent(skillId)}`);
}

export async function installCuratedSkill(
  skillId: string,
  options?: { force?: boolean },
): Promise<CuratedSkillInstallResponse> {
  return requestJson<CuratedSkillInstallResponse>(
    `/api/genesis/skills/curated/${encodeURIComponent(skillId)}/install`,
    {
      method: 'POST',
      body: JSON.stringify({ force: Boolean(options?.force) }),
    },
  );
}
