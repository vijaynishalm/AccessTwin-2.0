import { session } from '../auth/session.ts';
import type {
  AccessPermissions,
  ApiStatus,
  Assessment,
  ClientItem,
  GraphResponse,
  GroupItem,
  HybridResponse,
  IdentityItem,
  IdentityMe,
  InventoryPage,
  RecommendationRequest,
  RecommendationsResponse,
  RoleItem,
  SimulationRequest,
  SimulationResponse,
  SnapshotPage,
} from '../types/api';

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

function safeDetail(status: number, payload: unknown) {
  const detail = (payload as {detail?: unknown})?.detail;
  if (status !== 422 || !Array.isArray(detail)) return 'Request failed (HTTP ' + status + ').';
  const fields = ['changes', 'required', 'identity_id', 'source', 'target', 'relationship', 'snapshot_id', 'offset', 'limit'];
  return detail.slice(0, 5).map(item => {
    const field = Array.isArray(item?.loc) && item.loc.find((part: unknown) =>
        typeof part === 'string' && fields.includes(part));
      const label = field === 'required' ? 'Required access' : field;
    return (label || 'Request') + (item?.type === 'missing' ? ' is required.' : ' is invalid.');
  }).join(' ') || 'Invalid request.';
}

export function createClient(operation?: AbortSignal) {
  const signal = operation ? AbortSignal.any([session.signal, operation]) : session.signal;

  async function requestJson<T>(
    path: string,
    token: string | null,
    init: RequestInit = {},
  ): Promise<T> {
    const headers = new Headers(init.headers);
    if (token) {
      headers.set('Authorization', `Bearer ${token}`);
    }
    if (init.body && !headers.has('Content-Type')) {
      headers.set('Content-Type', 'application/json');
    }

    signal.throwIfAborted();
    const response = await fetch(path, { ...init, headers, signal, redirect: 'error', cache: 'no-store' });
    signal.throwIfAborted();
    if (!response.ok) {
      if (token && response.status === 401) session.onRejected?.();
      const detail = response.status === 422 ? await response.json().catch(() => null) : null;
      signal.throwIfAborted();
      throw new ApiError(response.status, safeDetail(response.status, detail));
    }
    const data = await response.json().catch(() => { throw new Error('Invalid API response.'); });
    signal.throwIfAborted();
    const url = new URL(path, 'https://local.invalid');
    const org = url.pathname.startsWith('/api/v1/organizations/') && url.pathname.split('/')[4];
    const snapshot = url.searchParams.get('snapshot_id');
    if (org) {
      const scope = data.snapshot ?? data.rules ?? data;
      const inventory = Array.isArray(data.items);
      if ((!inventory && scope.organization_id !== org) ||
          (snapshot && scope.snapshot_id !== snapshot) ||
          (inventory && data.items.some((item: {organization_id: string; snapshot_id: string}) =>
            item.organization_id !== org || (snapshot && item.snapshot_id !== snapshot)))) {
        throw new Error('Response does not match the selected workspace.');
      }
    }
    return data as T;
  }

  function withQuery(base: string, params: Record<string, string | number | null | undefined>): string {
    const search = new URLSearchParams();
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null && value !== '') {
        search.set(key, String(value));
      }
    }
    const qs = search.toString();
    return qs ? `${base}?${qs}` : base;
  }

  return {
    health: () => requestJson<{ status: string }>('/health', null),
    ready: () => requestJson<{ status: string }>('/ready', null),
    status: () => requestJson<ApiStatus>('/api/v1/status', null),

    me: (token: string) => requestJson<IdentityMe>('/api/v1/auth/me', token),
    permissions: (token: string) => requestJson<AccessPermissions>('/api/v1/auth/permissions', token),

    syncStatus: (token: string, orgId: string, offset = 0, limit = 50) =>
      requestJson<SnapshotPage>(
        withQuery(`/api/v1/organizations/${orgId}/sync/status`, { offset, limit }),
        token,
      ),

    identities: (token: string, orgId: string, snapshotId: string | null, offset = 0, limit = 50) =>
      requestJson<InventoryPage<IdentityItem>>(
        withQuery(`/api/v1/organizations/${orgId}/identities`, { snapshot_id: snapshotId, offset, limit }),
        token,
      ),

    clients: (token: string, orgId: string, snapshotId: string | null, offset = 0, limit = 50) =>
      requestJson<InventoryPage<ClientItem>>(
        withQuery(`/api/v1/organizations/${orgId}/clients`, { snapshot_id: snapshotId, offset, limit }),
        token,
      ),

    groups: (token: string, orgId: string, snapshotId: string | null, offset = 0, limit = 50) =>
      requestJson<InventoryPage<GroupItem>>(
        withQuery(`/api/v1/organizations/${orgId}/groups`, { snapshot_id: snapshotId, offset, limit }),
        token,
      ),

    roles: (token: string, orgId: string, snapshotId: string | null, offset = 0, limit = 50) =>
      requestJson<InventoryPage<RoleItem>>(
        withQuery(`/api/v1/organizations/${orgId}/roles`, { snapshot_id: snapshotId, offset, limit }),
        token,
      ),

    graph: (token: string, orgId: string, snapshotId: string | null) =>
      requestJson<GraphResponse>(
        withQuery(`/api/v1/organizations/${orgId}/graph`, { snapshot_id: snapshotId }),
        token,
      ),

    risks: (token: string, orgId: string, snapshotId: string | null) =>
      requestJson<Assessment>(
        withQuery(`/api/v1/organizations/${orgId}/risks`, { snapshot_id: snapshotId }),
        token,
      ),

    hybridRisks: (token: string, orgId: string, snapshotId: string | null) =>
      requestJson<HybridResponse>(
        withQuery(`/api/v1/organizations/${orgId}/risks/hybrid`, { snapshot_id: snapshotId }),
        token,
      ),

    simulate: (token: string, orgId: string, snapshotId: string | null, body: SimulationRequest) =>
      requestJson<SimulationResponse>(
        withQuery(`/api/v1/organizations/${orgId}/simulations`, { snapshot_id: snapshotId }),
        token,
        { method: 'POST', body: JSON.stringify(body) },
      ),

    recommend: (token: string, orgId: string, snapshotId: string | null, body: RecommendationRequest) =>
      requestJson<RecommendationsResponse>(
        withQuery(`/api/v1/organizations/${orgId}/recommendations`, { snapshot_id: snapshotId }),
        token,
        { method: 'POST', body: JSON.stringify(body) },
      ),
  };
}
