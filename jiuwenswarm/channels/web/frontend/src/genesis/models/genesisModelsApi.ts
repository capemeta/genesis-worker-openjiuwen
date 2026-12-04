/**
 * Client for WorkPal's local /api/genesis/models/* enterprise model endpoints.
 */

import i18n from '../../i18n';
import type { GenesisAuthErrorInfo } from '../auth/genesisAuthApi';

export const GENESIS_PLATFORM_MODEL_SOURCE = 'genesis-platform';

export type GenesisModelResourceScope = 'tenant' | 'user';

export interface GenesisEnterpriseModel {
  id: string;
  display_name: string;
  provider_code?: string;
  provider_name?: string;
  resource_scope?: GenesisModelResourceScope;
  is_default: boolean;
  supports_stream: boolean;
  supports_tools: boolean;
  context_window: number | null;
  created: number;
  owned_by: string;
}

export function isGenesisPersonalModel(model: Pick<GenesisEnterpriseModel, 'resource_scope' | 'owned_by'>): boolean {
  return model.resource_scope === 'user' || model.owned_by === 'user';
}

export interface GenesisQuotaSummary {
  period: string;
  reset_at: string;
  user_used_tokens: number;
  user_limit_tokens: number | null;
  user_remaining_tokens: number | null;
  tenant_used_tokens: number;
  tenant_limit_tokens: number | null;
  tenant_remaining_tokens: number | null;
}

export interface GenesisModelCatalogResponse {
  authenticated: boolean;
  gateway_ready: boolean;
  tenant_name: string;
  models: GenesisEnterpriseModel[];
  quota: GenesisQuotaSummary | null;
  synced_at: number | null;
  error: GenesisAuthErrorInfo | null;
}

const API_PREFIX = '/api/genesis/models';

async function requestCatalog(path: string, method: 'GET' | 'POST'): Promise<GenesisModelCatalogResponse> {
  try {
    const resp = await fetch(`${API_PREFIX}${path}`, {
      method,
      headers: {
        Accept: 'application/json',
        'X-Genesis-Origin': window.location.origin,
      },
    });
    const contentType = resp.headers.get('content-type') || '';
    if (!contentType.includes('application/json')) {
      return {
        authenticated: false,
        gateway_ready: false,
        tenant_name: '',
        models: [],
        quota: null,
        synced_at: null,
        error: {
          code: 'LOCAL_SERVICE_UNAVAILABLE',
          message: '本地企业模型服务暂不可用',
          hint: i18n.t('genesis.localServiceRetryHint'),
          detail: `HTTP ${resp.status}`,
          recoverable: true,
        },
      };
    }
    const data = (await resp.json()) as GenesisModelCatalogResponse;
    return data;
  } catch (err) {
    return {
      authenticated: false,
      gateway_ready: false,
      tenant_name: '',
      models: [],
      quota: null,
      synced_at: null,
      error: {
        code: 'LOCAL_NETWORK_ERROR',
        message: '无法连接本地企业模型服务',
        hint: '请稍后重试，本地自定义模型不受影响。',
        detail: err instanceof Error ? err.message : String(err),
        recoverable: true,
      },
    };
  }
}

export function fetchGenesisModelCatalog(): Promise<GenesisModelCatalogResponse> {
  return requestCatalog('/catalog', 'GET');
}

export function syncGenesisModelCatalog(): Promise<GenesisModelCatalogResponse> {
  return requestCatalog('/sync', 'POST');
}
