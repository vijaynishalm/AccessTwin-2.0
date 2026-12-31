const KEYCLOAK_BASE = import.meta.env?.VITE_KEYCLOAK_URL ?? 'http://localhost:8080';
const KEYCLOAK_REALM = import.meta.env?.VITE_KEYCLOAK_REALM ?? 'accesstwin-demo-tech';
const CLIENT_ID = import.meta.env?.VITE_KEYCLOAK_CLIENT_ID ?? 'accesstwin-frontend';

const OIDC_BASE = `${KEYCLOAK_BASE}/realms/${KEYCLOAK_REALM}/protocol/openid-connect`;
const PKCE_TX_KEY = 'accesstwin_pkce_tx';

export interface AuthTokens {
  accessToken: string;
  refreshToken: string | null;
  expiresAt: number;
}


export const OIDC_CONFIG = {
  keycloakBase: KEYCLOAK_BASE,
  realm: KEYCLOAK_REALM,
  clientId: CLIENT_ID,
  redirectUri: typeof window !== 'undefined' ? `${window.location.origin}/auth/callback` : 'http://localhost:5173/auth/callback',
  issuerUrl: `${KEYCLOAK_BASE}/realms/${KEYCLOAK_REALM}`,
};

function base64UrlEncode(bytes: Uint8Array): string {
  let binary = '';
  for (let i = 0; i < bytes.length; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

function randomUrlSafeString(byteLength = 48): string {
  const bytes = new Uint8Array(byteLength);
  crypto.getRandomValues(bytes);
  return base64UrlEncode(bytes);
}

async function sha256Challenge(verifier: string): Promise<string> {
  const encoded = new TextEncoder().encode(verifier);
  const digest = await crypto.subtle.digest('SHA-256', encoded);
  return base64UrlEncode(new Uint8Array(digest));
}

export async function startKeycloakLogin(signal: AbortSignal): Promise<void> {
  const codeVerifier = randomUrlSafeString(48);
  const state = randomUrlSafeString(24);
  const codeChallenge = await sha256Challenge(codeVerifier);

  signal.throwIfAborted();
  sessionStorage.setItem(PKCE_TX_KEY, JSON.stringify({ state, codeVerifier, created: Date.now() }));

  const params = new URLSearchParams({
    client_id: CLIENT_ID,
    redirect_uri: OIDC_CONFIG.redirectUri,
    response_type: 'code',
    scope: 'openid',
    state,
    code_challenge: codeChallenge,
    code_challenge_method: 'S256',
  });

  window.location.assign(`${OIDC_BASE}/auth?${params.toString()}`);
}

export async function completeKeycloakCallback(search: string, signal: AbortSignal): Promise<AuthTokens> {
  const params = new URLSearchParams(search);
  const raw = sessionStorage.getItem(PKCE_TX_KEY);
  const invalid = new Error('Invalid or expired sign-in. Please try again.');
  if (!raw) throw invalid;
  let tx;
  try { tx = JSON.parse(raw); } catch { throw invalid; }
  const age = Date.now() - tx?.created;
  if (!Number.isFinite(tx?.created) || age < 0 || age > 600_000) {
    sessionStorage.removeItem(PKCE_TX_KEY);
    throw invalid;
  }
  if (typeof tx.state !== 'string' || !tx.state || params.getAll('state').length !== 1 || params.get('state') !== tx.state) throw invalid;
  sessionStorage.removeItem(PKCE_TX_KEY);
  const code = params.get('code');
  if (params.has('error') || !code || params.getAll('code').length !== 1 || typeof tx.codeVerifier !== 'string' || !/^[A-Za-z0-9_-]{64}$/.test(tx.codeVerifier)) throw invalid;

  const body = new URLSearchParams({
    grant_type: 'authorization_code',
    client_id: CLIENT_ID,
    redirect_uri: OIDC_CONFIG.redirectUri,
    code,
    code_verifier: tx.codeVerifier,
  });

  return exchange(body, signal, null);
}

export function refreshKeycloakToken(refreshToken: string, signal: AbortSignal) {
  return exchange(new URLSearchParams({
    grant_type: 'refresh_token', client_id: CLIENT_ID, refresh_token: refreshToken,
  }), signal, refreshToken);
}

async function exchange(body: URLSearchParams, signal: AbortSignal, previous: string | null): Promise<AuthTokens> {
  const response = await fetch(OIDC_BASE + '/token', {
    method: 'POST', body, signal, redirect: 'error', cache: 'no-store',
  });
  const invalid = new Error('Sign-in could not be verified.');
  if (!response.ok) throw invalid;
  const data = await response.json().catch(() => { throw invalid; });
  signal.throwIfAborted();
  if (typeof data?.access_token !== 'string' || !data.access_token ||
      !Number.isFinite(data.expires_in) || data.expires_in <= 0 ||
      (data.refresh_token != null && typeof data.refresh_token !== 'string')) throw invalid;
  // Identity comes exclusively from the API's verified bearer token.
  // Never retain, decode or forward an ID token, including during logout.
  return {
    accessToken: data.access_token,
    refreshToken: data.refresh_token ?? previous,
    expiresAt: Date.now() + data.expires_in * 1000,
  };
}

export function buildKeycloakLogoutUrl() {
  const params = new URLSearchParams({
    post_logout_redirect_uri: window.location.origin,
    client_id: CLIENT_ID,
  });
  return OIDC_BASE + '/logout?' + params;
}
