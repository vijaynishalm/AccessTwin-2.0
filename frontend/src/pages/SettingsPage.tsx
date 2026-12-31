import { useEffect, useState } from 'react';
import { useLatest } from '../api/useLatest';
import { createClient } from '../api/client';
import { OIDC_CONFIG } from '../auth/pkce';
import type { AccessPermissions, ApiStatus, IdentityMe } from '../types/api';

interface SettingsPageProps {
  me: IdentityMe;
  access: AccessPermissions;
  onLogout: () => void;
}

export function SettingsPage({ me, access, onLogout }: SettingsPageProps) {
  const [backendStatus, setBackendStatus] = useState<{
    health: string;
    ready: string;
    api: ApiStatus | null;
  }>({ health: 'checking...', ready: 'checking...', api: null });

  const graphRequest = useLatest();
  useEffect(() => {
    const apiClient = createClient(graphRequest.begin());
    let active = true;
    Promise.allSettled([apiClient.health(), apiClient.ready(), apiClient.status()]).then(([h, r, s]) => {
      if (!active) return;
      setBackendStatus({
        health: h.status === 'fulfilled' ? h.value.status : 'unreachable',
        ready: r.status === 'fulfilled' ? r.value.status : 'unavailable',
        api: s.status === 'fulfilled' ? s.value : null,
      });
    });
    return () => {
      active = false;
      graphRequest.cancel();
    };
  }, []);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Settings &amp; Session</h1>
          <p className="page-subtitle">
            Authenticated Keycloak identity, organization scope, effective RBAC permissions, and session controls.
          </p>
        </div>
        <button type="button" className="btn btn-primary" onClick={onLogout}>
          Sign out of Keycloak
        </button>
      </div>

      <div className="two-col-grid">
        <section className="panel" aria-label="Authenticated user">
          <div className="panel-header">
            <h3 className="panel-title">Authenticated Identity</h3>
          </div>
          <dl className="kv-list">
            <div className="kv-row">
              <dt className="kv-key">Subject (sub)</dt>
              <dd className="kv-val mono">{me.sub}</dd>
            </div>
            <div className="kv-row">
              <dt className="kv-key">Issuer (iss)</dt>
              <dd className="kv-val mono">{me.iss}</dd>
            </div>
            <div className="kv-row">
              <dt className="kv-key">OIDC Client</dt>
              <dd className="kv-val mono">{OIDC_CONFIG.clientId}</dd>
            </div>
            <div className="kv-row">
              <dt className="kv-key">Token Storage</dt>
              <dd className="kv-val">In-memory only (not persisted to localStorage)</dd>
            </div>
          </dl>
        </section>

        <section className="panel" aria-label="Organization and backend health">
          <div className="panel-header">
            <h3 className="panel-title">Organization &amp; Backend</h3>
          </div>
          <dl className="kv-list">
            <div className="kv-row">
              <dt className="kv-key">Organization ID</dt>
              <dd className="kv-val mono">{access.organization_id ?? 'None (Platform Authority)'}</dd>
            </div>
            <div className="kv-row">
              <dt className="kv-key">API Health</dt>
              <dd className="kv-val mono">{backendStatus.health}</dd>
            </div>
            <div className="kv-row">
              <dt className="kv-key">Database Readiness</dt>
              <dd className="kv-val mono">{backendStatus.ready}</dd>
            </div>
            <div className="kv-row">
              <dt className="kv-key">API Version</dt>
              <dd className="kv-val mono">
                {backendStatus.api ? `${backendStatus.api.service} ${backendStatus.api.api_version}` : '—'}
              </dd>
            </div>
          </dl>
        </section>
      </div>

      <section className="panel" style={{ marginTop: '16px' }} aria-label="Effective permissions">
        <div className="panel-header">
          <h3 className="panel-title">Effective Permissions ({access.permissions.length})</h3>
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
          {access.permissions.map((perm) => (
            <span key={perm} className="badge badge-graph mono">
              {perm}
            </span>
          ))}
          {access.permissions.length === 0 && (
            <span style={{ color: 'var(--text-muted)', fontSize: '13px' }}>No permissions granted.</span>
          )}
        </div>
      </section>
    </div>
  );
}
