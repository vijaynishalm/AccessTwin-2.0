import { OIDC_CONFIG } from '../auth/pkce';
import { BrandLogo } from '../components/BrandLogo';

interface LoginPageProps {
  onLogin: () => void;
  authError: string | null;
  processingCallback: boolean;
}

export function LoginPage({ onLogin, authError, processingCallback }: LoginPageProps) {
  return (
    <main className="login-screen">
      <section className="login-card" aria-label="Sign in">
        <BrandLogo size="lg" />

        <div style={{ borderTop: '1px solid var(--border)', paddingTop: '16px' }}>
          <h1 style={{ margin: '0 0 6px', fontSize: '18px', fontFamily: 'var(--font-display)' }}>
            Sign in to your workspace
          </h1>
          <p style={{ margin: 0, fontSize: '13px', color: 'var(--text-secondary)' }}>
            AccessTwin 2.0 authenticates via your organization&apos;s Keycloak realm using OAuth 2.0 PKCE (S256).
            Session tokens remain strictly in memory.
          </p>
        </div>

        {authError && (
          <div className="notice notice-error" role="alert">
            <span>{authError}</span>
          </div>
        )}

        <button
          type="button"
          className="btn btn-primary"
          disabled={processingCallback}
          onClick={onLogin}
          style={{ width: '100%', padding: '11px 16px' }}
        >
          {processingCallback ? 'Completing Keycloak sign-in...' : 'Sign in with Keycloak'}
        </button>

        <details className="disclosure">
          <summary>
            <span>Technical OIDC Configuration</span>
            <span style={{ fontSize: '11px', color: 'var(--text-muted)' }}>PKCE S256</span>
          </summary>
          <dl className="kv-list">
            <div className="kv-row">
              <dt className="kv-key">OIDC Client</dt>
              <dd className="kv-val mono">{OIDC_CONFIG.clientId}</dd>
            </div>
            <div className="kv-row">
              <dt className="kv-key">Realm</dt>
              <dd className="kv-val mono">{OIDC_CONFIG.realm}</dd>
            </div>
            <div className="kv-row">
              <dt className="kv-key">Callback URI</dt>
              <dd className="kv-val mono">{OIDC_CONFIG.redirectUri}</dd>
            </div>
          </dl>
        </details>
      </section>
    </main>
  );
}
