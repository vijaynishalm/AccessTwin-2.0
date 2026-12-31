import { useEffect, useState } from 'react';
import { useLatest } from '../api/useLatest';
import { createClient } from '../api/client';
import {
  HorizontalBarList,
  IdentityCompositionDonut,
  MlAgreementCard,
  SnapshotTrendChart,
} from '../components/Charts';
import { InfoTooltip } from '../components/InfoTooltip';
import { EmptyState, ErrorState, LoadingState } from '../components/StateViews';
import type { Assessment, GraphResponse, HybridResponse, Permission, SnapshotItem } from '../types/api';

interface DashboardPageProps {
  token: string;
  organizationId: string;
  snapshotId: string | null;
  snapshots: SnapshotItem[];
  permissions: Permission[];
  onReauth: () => void;
}

export function DashboardPage({
  token,
  organizationId,
  snapshotId,
  snapshots,
  permissions,
  onReauth,
}: DashboardPageProps) {
  const [graph, setGraph] = useState<GraphResponse | null>(null);
  const [risks, setRisks] = useState<Assessment | null>(null);
  const [hybrid, setHybrid] = useState<HybridResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  const canViewRisks = permissions.includes('risks.view');

  const request = useLatest();
  const load = async () => {
    const signal = request.begin();
    const apiClient = createClient(signal);
    setLoading(true);
    setError(null);
    try {
      const [graphRes, risksRes, hybridRes] = await Promise.all([
        apiClient.graph(token, organizationId, snapshotId),
        canViewRisks ? apiClient.risks(token, organizationId, snapshotId) : Promise.resolve(null),
        canViewRisks ? apiClient.hybridRisks(token, organizationId, snapshotId) : Promise.resolve(null),
      ]);
      if (signal.aborted) return;
      setGraph(graphRes);
      setRisks(risksRes);
      setHybrid(hybridRes);
    } catch (err) {
      if (!signal.aborted) setError(err);
    } finally {
      if (!signal.aborted) setLoading(false);
    }
  };

  useEffect(() => {
    if (snapshots.length === 0) {
      setLoading(false);
      return;
    }
    void load();
  }, [token, organizationId, snapshotId, snapshots.length]);

  if (snapshots.length === 0) {
    return (
      <EmptyState
        title="No published identity snapshots"
        description="This organization has no published Keycloak snapshot yet. Run the identity synchronization pipeline to populate inventory, graph, and risk intelligence."
      />
    );
  }

  if (loading) return <LoadingState label="Loading dashboard intelligence..." />;
  if (error) return <ErrorState error={error} onRetry={() => void load()} onReauth={onReauth} />;
  if (!graph) return null;

  const activeSnap =
    snapshots.find((s) => s.snapshot_id === graph.snapshot.snapshot_id);
  if (!activeSnap || activeSnap.snapshot_id !== snapshotId) return <EmptyState title="Snapshot unavailable" description="Select a published snapshot." />;

  const mlBadgeClass =
    hybrid?.model_status === 'available'
      ? 'badge-ml'
      : hybrid?.model_status === 'disabled'
        ? 'badge-neutral'
        : 'badge-medium';

  const mlFlaggedCount = hybrid?.identities.filter((i) => i.advisory_review).length ?? 0;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Security Posture Overview</h1>
          <p className="page-subtitle">
            Snapshot <span className="mono">{graph.snapshot.snapshot_id}</span> &middot; Published{' '}
            {new Date(graph.snapshot.published_at).toLocaleString()}
          </p>
        </div>
        <button type="button" className="btn btn-sm" onClick={() => void load()}>
          Refresh
        </button>
      </div>

      <section className="kpi-grid" aria-label="Key posture metrics">
        <div className="kpi-card">
          <div className="kpi-label">
            <span>Human Identities</span>
            <span className="badge badge-healthy">Humans</span>
          </div>
          <div className="kpi-value">{activeSnap.humans}</div>
          <div className="kpi-meta">{activeSnap.groups} groups mapped</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">
            <span>Machine Identities</span>
            <span className="badge badge-ml">Services</span>
          </div>
          <div className="kpi-value">{activeSnap.services}</div>
          <div className="kpi-meta">{activeSnap.clients} OIDC clients</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">
            <span>Graph Topology</span>
            <span className="badge badge-graph">NetworkX</span>
          </div>
          <div className="kpi-value">{graph.metrics.total_nodes}</div>
          <div className="kpi-meta">
            {graph.metrics.total_edges} edges &middot; {graph.metrics.weakly_connected_components} components
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
              Rule Findings
              <InfoTooltip
                text="Deterministic policy findings (R001–R005) evaluated by the server-owned rule engine."
                label="Rule findings info"
              />
            </span>
            <span className={`badge ${(risks?.severity_counts.high ?? 0) > 0 ? 'badge-high' : 'badge-healthy'}`}>
              {risks ? `${risks.findings.length} total` : 'Restricted'}
            </span>
          </div>
          <div className="kpi-value">{risks ? risks.findings.length : '—'}</div>
          <div className="kpi-meta">
            {risks
              ? `${risks.severity_counts.high} high · ${risks.severity_counts.medium} medium · ${risks.severity_counts.low} low`
              : 'Requires risks.view'}
          </div>
        </div>

        <div className="kpi-card" style={{ borderColor: 'rgba(139, 124, 255, 0.28)' }}>
          <div className="kpi-label">
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
              ML Advisory
              <InfoTooltip
                text="Experimental outlier detection (Isolation Forest + LOF). Advisory only, separate from rule findings."
                label="ML advisory info"
              />
            </span>
            <span className={`badge ${mlBadgeClass}`}>{hybrid?.model_status ?? 'N/A'}</span>
          </div>
          <div className="kpi-value" style={{ fontSize: '18px', paddingTop: '4px' }}>
            {hybrid?.model_status === 'available'
              ? `${mlFlaggedCount} Advisory`
              : hybrid?.model_status ?? 'Unavailable'}
          </div>
          <div className="kpi-meta">
            {hybrid?.insufficient_data
              ? 'Insufficient data (<40 or singleton)'
              : hybrid
                ? `Experimental · ${hybrid.model_version}`
                : 'Advisory only'}
          </div>
        </div>
      </section>

      <div className="two-col-grid" style={{ marginBottom: '16px' }}>
        <IdentityCompositionDonut
          humans={graph.metrics.nodes_by_type.human ?? activeSnap.humans}
          machines={graph.metrics.nodes_by_type.machine ?? activeSnap.services}
        />

        <HorizontalBarList
          title="Entity Breakdown (Snapshot)"
          tooltip="Total graph nodes grouped by entity type in this published snapshot."
          items={[
            { label: 'Human Identities', value: graph.metrics.nodes_by_type.human ?? 0, color: '#C6F65C' },
            { label: 'Machine Identities', value: graph.metrics.nodes_by_type.machine ?? 0, color: '#8B7CFF' },
            { label: 'Groups', value: graph.metrics.nodes_by_type.group ?? 0, color: '#38BDF8' },
            { label: 'Roles', value: graph.metrics.nodes_by_type.role ?? 0, color: '#F2B84B' },
            { label: 'Clients', value: graph.metrics.nodes_by_type.client ?? 0, color: '#34D399' },
          ]}
        />
      </div>

      <div className="two-col-grid" style={{ marginBottom: '16px' }}>
        <HorizontalBarList
          title="Deterministic Rule Findings"
          tooltip="Policy-driven findings from rules R001–R005. Distinct from experimental ML advisory signals."
          badge={<span className="badge badge-neutral">Policy Engine</span>}
          items={[
            { label: 'High Severity', value: risks?.severity_counts.high ?? 0, color: '#F05252' },
            { label: 'Medium Severity', value: risks?.severity_counts.medium ?? 0, color: '#F2B84B' },
            { label: 'Low Severity', value: risks?.severity_counts.low ?? 0, color: '#34D399' },
          ]}
        />

        <MlAgreementCard hybrid={hybrid} canViewRisks={canViewRisks} />
      </div>

      <SnapshotTrendChart snapshots={snapshots} />
    </div>
  );
}
