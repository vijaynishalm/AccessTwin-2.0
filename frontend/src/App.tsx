import { useCallback, useEffect, useRef, useState } from 'react';
import { session } from './auth/session';
import { scopeKey } from './api/scope';
import { useLatest } from './api/useLatest';
import { createClient } from './api/client';
import {
  type AuthTokens,
  buildKeycloakLogoutUrl,
  completeKeycloakCallback,
  refreshKeycloakToken,
  startKeycloakLogin,
} from './auth/pkce';
import { type PageId, Sidebar } from './components/Sidebar';
import { EmptyState, ErrorState, LoadingState } from './components/StateViews';
import { TopBar } from './components/TopBar';
import { DashboardPage } from './pages/DashboardPage';
import { GraphPage } from './pages/GraphPage';
import { InventoryPage } from './pages/InventoryPage';
import { LoginPage } from './pages/LoginPage';
import { RecommendationsPage } from './pages/RecommendationsPage';
import { RiskPage } from './pages/RiskPage';
import { SettingsPage } from './pages/SettingsPage';
import { SimulatorPage } from './pages/SimulatorPage';
import type { AccessPermissions, IdentityMe, SnapshotItem } from './types/api';

export function App() {
  const [tokens, setTokens] = useState<AuthTokens | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);
  const [processingCallback, setProcessingCallback] = useState(false);

  const [me, setMe] = useState<IdentityMe | null>(null);
  const [access, setAccess] = useState<AccessPermissions | null>(null);
  const [snapshots, setSnapshots] = useState<SnapshotItem[]>([]);
  const [selectedSnapshotId, setSelectedSnapshotId] = useState<string | null>(null);
  const [sessionLoading, setSessionLoading] = useState(false);
  const [sessionError, setSessionError] = useState<unknown>(null);

  const [currentPage, setCurrentPage] = useState<PageId>('dashboard');
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

  const refreshTimerRef = useRef<number | null>(null);
  const context = useLatest();

  const clearSessionState = useCallback(() => {
    session.reset();
    context.cancel();
    if (refreshTimerRef.current !== null) window.clearTimeout(refreshTimerRef.current);
    refreshTimerRef.current = null;
    setTokens(null);
    setMe(null);
    setAccess(null);
    setSnapshots([]);
    setSelectedSnapshotId(null);
    setSessionError(null);
    setSessionLoading(false);
    setProcessingCallback(false);
    setCurrentPage('dashboard');
  }, [context]);

  const rejectSession = useCallback(() => {
    clearSessionState();
    setAuthError('Session expired or rejected. Please sign in again.');
  }, [clearSessionState]);

  useEffect(() => {
    session.onRejected = rejectSession;
    return () => { session.onRejected = undefined; };
  }, [rejectSession]);

  useEffect(() => {
    if (window.location.pathname !== '/auth/callback') return;
    const search = window.location.search;
    // Consume the callback URL synchronously, including during Strict Mode replay.
    window.history.replaceState({}, '', '/');
    clearSessionState();
    const signal = session.signal;
    setProcessingCallback(true);
    setAuthError(null);
    completeKeycloakCallback(search, signal).then(value => {
      if (signal.aborted) return;
      setTokens(value);
      setProcessingCallback(false);
    }).catch(() => {
      if (!signal.aborted) rejectSession();
    });
  }, [clearSessionState, rejectSession]);

  const loadSessionContext = useCallback(async (accessToken: string) => {
    const signal = context.begin();
    const api = createClient(signal);
    setSessionLoading(true);
    setSessionError(null);
    try {
      const [identity, grants] = await Promise.all([api.me(accessToken), api.permissions(accessToken)]);
      const history = grants.organization_id && grants.permissions.includes('identities.view')
        ? (await api.syncStatus(accessToken, grants.organization_id, 0, 50)).items : [];
      if (signal.aborted) return;
      setMe(identity);
      setAccess(grants);
      setSnapshots(history);
      setSelectedSnapshotId(prev => history.some(item => item.snapshot_id === prev)
        ? prev : history[0]?.snapshot_id ?? null);
      if (!grants.organization_id) setCurrentPage('settings');
    } catch (err) {
      if (!signal.aborted) setSessionError(err);
    } finally {
      if (!signal.aborted) setSessionLoading(false);
    }
  }, [context]);

  useEffect(() => {
    if (tokens) void loadSessionContext(tokens.accessToken);
  }, [tokens, loadSessionContext]);

  useEffect(() => {
    if (!tokens?.expiresAt) return;
    const remaining = tokens.expiresAt - Date.now();
    const refresh = tokens.refreshToken;
    const lead = refresh ? Math.min(45_000, Math.max(0, remaining * 0.25)) : 0;
    const signal = session.signal;
    refreshTimerRef.current = window.setTimeout(() => {
      if (signal.aborted) return;
      if (!refresh) return rejectSession();
      void session.refresh(
        active => refreshKeycloakToken(refresh, active),
        next => {
          session.reset();
          context.cancel();
          setSessionLoading(true);
          setTokens(next);
        },
        rejectSession,
      );
    }, Math.max(0, remaining - lead));
    return () => {
      if (refreshTimerRef.current !== null) window.clearTimeout(refreshTimerRef.current);
    };
  }, [tokens, context, rejectSession]);

  const handleLogout = () => {
    clearSessionState();
    window.location.assign(buildKeycloakLogoutUrl());
  };

  const handleReauth = () => {
    clearSessionState();
    const signal = session.signal;
    void startKeycloakLogin(signal).catch(() => {
      if (!signal.aborted) rejectSession();
    });
  };

  if (!tokens) {
    return <LoginPage onLogin={handleReauth} authError={authError} processingCallback={processingCallback} />;
  }

  if (sessionError || sessionLoading || !me || !access) {
    if (sessionError) {
      return (
        <main className="page-content">
          <ErrorState
            error={sessionError}
            onRetry={() => void loadSessionContext(tokens.accessToken)}
            onReauth={handleReauth}
          />
        </main>
      );
    }
    return (
      <main className="page-content">
        <LoadingState label="Verifying Keycloak session and organization permissions..." />
      </main>
    );
  }

  const orgId = access.organization_id;
  const perms = access.permissions;

  const renderPage = () => {
    if (currentPage === 'settings') {
      return <SettingsPage me={me} access={access} onLogout={handleLogout} />;
    }

    if (!orgId) {
      return (
        <EmptyState
          title="Platform Scope Active"
          description="Organization-scoped identity, graph, risk, and simulation views require an organization-scoped role."
          action={
            <button type="button" className="btn" onClick={() => setCurrentPage('settings')}>
              View Settings &amp; Permissions
            </button>
          }
        />
      );
    }

    if (currentPage !== 'dashboard' && !selectedSnapshotId) {
      return <EmptyState title="No published snapshot" description="Select a published snapshot to continue." />;
    }
    switch (currentPage) {
      case 'dashboard':
        return (
          <DashboardPage
            token={tokens.accessToken}
            organizationId={orgId}
            snapshotId={selectedSnapshotId}
            snapshots={snapshots}
            permissions={perms}
            onReauth={handleReauth}
          />
        );
      case 'inventory':
        return (
          <InventoryPage
            token={tokens.accessToken}
            organizationId={orgId}
            snapshotId={selectedSnapshotId}
            onReauth={handleReauth}
          />
        );
      case 'graph':
        return (
          <GraphPage
            token={tokens.accessToken}
            organizationId={orgId}
            snapshotId={selectedSnapshotId}
            onReauth={handleReauth}
          />
        );
      case 'risks':
        return (
          <RiskPage
            token={tokens.accessToken}
            organizationId={orgId}
            snapshotId={selectedSnapshotId}
            onReauth={handleReauth}
          />
        );
      case 'simulator':
        return (
          <SimulatorPage
            token={tokens.accessToken}
            organizationId={orgId}
            snapshotId={selectedSnapshotId}
            onReauth={handleReauth}
          />
        );
      case 'recommendations':
        return (
          <RecommendationsPage
            token={tokens.accessToken}
            organizationId={orgId}
            snapshotId={selectedSnapshotId}
            onReauth={handleReauth}
          />
        );
    }
  };

  return (
    <div className={`app-shell ${sidebarCollapsed ? 'sidebar-collapsed' : ''}`}>
      <Sidebar
        currentPage={currentPage}
        onSelectPage={setCurrentPage}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
        permissions={perms}
        organizationId={orgId}
      />

      <div className="app-main-area">
        <TopBar
          organizationId={orgId}
          subject={me.sub}
          permissions={perms}
          snapshots={snapshots}
          selectedSnapshotId={selectedSnapshotId}
          onSelectSnapshot={setSelectedSnapshotId}
          onOpenSettings={() => setCurrentPage('settings')}
          currentPage={currentPage}
        />

        <main className="page-content" key={scopeKey(session.generation, orgId, selectedSnapshotId)}>{renderPage()}</main>
      </div>
    </div>
  );
}
