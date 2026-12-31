import { declaration, emptyWarning } from '../api/scope';
import { useEffect, useMemo, useState } from 'react';
import { useLatest } from '../api/useLatest';
import { createClient } from '../api/client';
import { EmptyState, ErrorState, LoadingState } from '../components/StateViews';
import type { GraphResponse, RecommendationsResponse } from '../types/api';
import { buildGraphLabelMap, formatEntityLabel } from '../utils/identityLabels';

interface RecommendationsPageProps {
  token: string;
  organizationId: string;
  snapshotId: string | null;
  onReauth: () => void;
}

export function RecommendationsPage({
  token,
  organizationId,
  snapshotId,
  onReauth,
}: RecommendationsPageProps) {
  const [graph, setGraph] = useState<GraphResponse | null>(null);
  const [identityId, setIdentityId] = useState<string>('');
  const [requiredRoles, setRequiredRoles] = useState<string[]>([]);
  const [declareRequirement, setDeclareRequirement] = useState(false);
  const [result, setResult] = useState<RecommendationsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const submission = useLatest();
  const invalidate = () => {
    submission.cancel();
    setRunning(false);
    setResult(null);
    setError(null);
  };

  const graphRequest = useLatest();
  useEffect(() => {
    const apiClient = createClient(graphRequest.begin());
    let active = true;
    setLoading(true);
    setError(null);
    setResult(null);
    apiClient
      .graph(token, organizationId, snapshotId)
      .then((res) => {
        if (!active) return;
        setGraph(res);
        const first = res.nodes.find((n) => n.type === 'human' || n.type === 'machine')?.id ?? '';
        setIdentityId(first);
      })
      .catch((err) => {
        if (active) setError(err);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
      graphRequest.cancel();
    };
  }, [token, organizationId, snapshotId]);

  const labelMap = useMemo(() => (graph ? buildGraphLabelMap(graph.nodes) : new Map()), [graph]);

  const resolveLabel = (id: string, fallbackKind?: string) => {
    const info = labelMap.get(id);
    if (info) return info.label;
    return formatEntityLabel(id, null, fallbackKind);
  };

  const identityNodes = useMemo(
    () => (graph ? graph.nodes.filter((n) => n.type === 'human' || n.type === 'machine') : []),
    [graph],
  );

  const effectiveRoles = useMemo(() => {
    if (!graph || !identityId) return [];
    const set = new Set<string>();
    for (const e of graph.edges) {
      if (e.source === identityId && (e.relationship === 'direct_role' || e.relationship === 'inherited_role')) {
        set.add(e.target);
      }
    }
    return Array.from(set).sort();
  }, [graph, identityId]);

  const runRecommendations = async () => {
    if (!identityId) return;
    const required = declaration(identityId, requiredRoles, declareRequirement, () => window.confirm(emptyWarning));
    if (!required) return;
    const signal = submission.begin();
    const apiClient = createClient(signal);
    setResult(null);
    setRunning(true);
    setError(null);
    try {
      const res = await apiClient.recommend(token, organizationId, snapshotId, {
        identity_id: identityId,
        required,
      });
      if (!signal.aborted) setResult(res);
    } catch (err) {
      if (!signal.aborted) setError(err);
    } finally {
      if (!signal.aborted) setRunning(false);
    }
  };

  if (loading) return <LoadingState label="Loading identity catalog for recommendations..." />;
  if (error && !graph) return <ErrorState error={error} onReauth={onReauth} />;
  if (!graph) return null;

  const getNoRecommendationsExplanation = (res: RecommendationsResponse): { title: string; description: string } => {
    if (res.before_count === 0) {
      return {
        title: 'No recommendations needed (0 rule-based findings)',
        description:
          'This identity currently has zero rule-based findings (R001–R005) under the active policy, so no remediation changes are required.',
      };
    }
    if (res.eligible_edges === 0 || res.evaluated === 0) {
      return {
        title: 'No eligible remediation candidates',
        description:
          'No removable 1- or 2-edge relationships were eligible for counterfactual evaluation on this identity.',
      };
    }
    if (res.rejected_required > 0 || res.rejected_unknown > 0) {
      return {
        title: 'Evaluated candidates were rejected',
        description: `Evaluated ${res.evaluated} candidate(s), but ${res.rejected_required} were rejected for violating declared required access and ${res.rejected_unknown} were rejected due to unknown safety (missing required-access declarations).`,
      };
    }
    return {
      title: 'No safe minimum-change recommendations',
      description: `Evaluated ${res.evaluated} candidate(s), but no 1- or 2-edge removal resolved a rule finding without introducing new findings.`,
    };
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Counterfactual Recommendations</h1>
          <p className="page-subtitle">
            Ranked minimum-change remediation candidates (bounded to 8 eligible edges). Simulation-only: no live
            Keycloak permissions can be altered.
          </p>
        </div>
        <button
          type="button"
          className="btn btn-primary"
          disabled={!identityId || running}
          onClick={() => void runRecommendations()}
        >
          {running ? 'Computing...' : 'Compute Recommendations'}
        </button>
      </div>

      <div className="panel" style={{ marginBottom: '16px' }}>
        <div className="two-col-grid">
          <div>
            <label style={{ display: 'block', fontSize: '12px', color: 'var(--text-secondary)', marginBottom: '6px' }}>
              Target Identity
            </label>
            <select
              className="select"
              value={identityId}
              onChange={(e) => {
                invalidate();
                setDeclareRequirement(false);
                setIdentityId(e.target.value);
                setRequiredRoles([]);
              }}
            >
              {identityNodes.map((n) => (
                <option key={n.id} value={n.id}>
                  {resolveLabel(n.id, n.type)} ({n.type})
                </option>
              ))}
            </select>

            <label style={{ display: 'flex', alignItems: 'center', gap: '8px', marginTop: '12px', fontSize: '13px' }}>
              <input
                type="checkbox"
                checked={declareRequirement}
                onChange={(e) => { invalidate(); setRequiredRoles([]); setDeclareRequirement(e.target.checked); }}
              />
              <span>Declare required roles. Unchecked means unknown safety. Declaring zero roles allows removal of all effective access.</span>
            </label>
          </div>

          <div>
            <div style={{ fontSize: '12px', color: 'var(--text-secondary)', marginBottom: '6px' }}>
              Required Roles to Preserve ({requiredRoles.length} selected)
            </div>
            <div
              style={{
                maxHeight: '140px',
                overflowY: 'auto',
                border: '1px solid var(--border)',
                borderRadius: 'var(--radius-sm)',
                padding: '8px',
                opacity: declareRequirement ? 1 : 0.45,
                display: 'grid',
                gap: '4px',
              }}
            >
              {effectiveRoles.map((roleId) => {
                const checked = requiredRoles.includes(roleId);
                return (
                  <label key={roleId} style={{ display: 'flex', gap: '8px', alignItems: 'center', fontSize: '12px' }}>
                    <input
                      type="checkbox"
                      disabled={!declareRequirement}
                      checked={checked}
                      onChange={() => {
                        invalidate();
                        setRequiredRoles((prev) =>
                          checked ? prev.filter((r) => r !== roleId) : [...prev, roleId],
                        );
                      }}
                    />
                    <span>{resolveLabel(roleId, 'role')}</span>
                  </label>
                );
              })}
            </div>
          </div>
        </div>
      </div>

      {Boolean(error) && (
        <div className="notice notice-error" style={{ marginBottom: '14px' }} role="alert">
          <span>{error instanceof Error ? error.message : 'Failed to compute recommendations.'}</span>
        </div>
      )}

      {result && (
        <div style={{ display: 'grid', gap: '14px' }}>
          {declareRequirement && requiredRoles.length === 0 && (
            <div className="notice" role="status">You confirmed zero required roles. These proposals may remove all effective access.</div>
          )}
          {(result.safety_unknown || result.search_truncated) && (
            <div className="notice notice-warn">
              <div>
                {result.safety_unknown && (
                  <div>
                    <strong>Unknown safety / insufficient evidence:</strong>{' '}
                    {result.rejected_unknown > 0
                      ? `${result.rejected_unknown} candidate(s) had unknown safety for affected identities without declared requirements.`
                      : 'No required-access baseline was declared for the target identity.'}
                  </div>
                )}
                {result.search_truncated && (
                  <div>
                    <strong>Bounded search truncated:</strong> Evaluated the first 8 of {result.eligible_edges}{' '}
                    eligible edges.
                  </div>
                )}
              </div>
            </div>
          )}

          <div className="kpi-grid">
            <div className="kpi-card">
              <div className="kpi-label">Evaluated Candidates</div>
              <div className="kpi-value">{result.evaluated}</div>
              <div className="kpi-meta">{result.eligible_edges} eligible edges</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Rejected (Required Lost)</div>
              <div className="kpi-value">{result.rejected_required}</div>
              <div className="kpi-meta">Preserved baseline violated</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Rejected (Unknown Safety)</div>
              <div className="kpi-value">{result.rejected_unknown}</div>
              <div className="kpi-meta">Insufficient requirement evidence</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Accepted Ranked</div>
              <div className="kpi-value">{result.recommendations.length}</div>
              <div className="kpi-meta">Baseline findings: {result.before_count}</div>
            </div>
          </div>

          {result.recommendations.length === 0 ? (
            (() => {
              const info = getNoRecommendationsExplanation(result);
              return <EmptyState title={info.title} description={info.description} />;
            })()
          ) : (
            <div style={{ display: 'grid', gap: '12px' }}>
              {result.recommendations.map((rec, idx) => (
                <article key={idx} className="panel">
                  <div className="panel-header">
                    <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                      <span className="badge badge-healthy">Rank #{idx + 1}</span>
                      <span className="badge badge-neutral">
                        Findings: {result.before_count} &rarr; {rec.remaining_count}
                      </span>
                      <span className="badge badge-graph">{rec.resolved.length} resolved</span>
                      <span className="badge badge-neutral">{rec.safety}</span>
                    </div>
                    <span className="badge badge-neutral">Simulation-only</span>
                  </div>

                  <div className="two-col-grid">
                    <div>
                      <div style={{ fontSize: '12px', fontWeight: 600, marginBottom: '6px' }}>
                        Proposed Edge Removals ({rec.changes.length})
                      </div>
                      <div style={{ display: 'grid', gap: '6px' }}>
                        {rec.changes.map((c, cIdx) => (
                          <div
                            key={cIdx}
                            style={{
                              display: 'flex',
                              alignItems: 'center',
                              gap: '8px',
                              fontSize: '12.5px',
                              padding: '6px 8px',
                              borderRadius: 'var(--radius-sm)',
                              backgroundColor: 'var(--bg-canvas)',
                              border: '1px solid var(--border)',
                            }}
                          >
                            <span className="badge badge-graph">{c.relationship}</span>
                            <span>
                              {resolveLabel(c.source)} &rarr; {resolveLabel(c.target)}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>

                    <div>
                      <div style={{ fontSize: '12px', fontWeight: 600, marginBottom: '6px' }}>
                        Supporting Evidence ({rec.resolved.length} resolved)
                      </div>
                      <div style={{ display: 'grid', gap: '6px' }}>
                        {rec.resolved.map((f) => (
                          <div key={f.finding_id} style={{ fontSize: '12.5px', color: 'var(--text-secondary)' }}>
                            <span className={`badge badge-${f.severity}`} style={{ marginRight: '6px' }}>
                              {f.rule_id} · {f.severity}
                            </span>
                            <span>{f.explanation}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
