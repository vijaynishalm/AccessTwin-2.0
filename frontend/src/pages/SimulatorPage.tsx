import { declaration, emptyWarning } from '../api/scope';
import { useEffect, useMemo, useState } from 'react';
import { useLatest } from '../api/useLatest';
import { createClient } from '../api/client';
import { InfoTooltip } from '../components/InfoTooltip';
import { ErrorState, LoadingState } from '../components/StateViews';
import type { Change, GraphResponse, Outcome, RemovableRelationship, SimulationResponse } from '../types/api';
import { buildGraphLabelMap, formatEntityLabel } from '../utils/identityLabels';

interface SimulatorPageProps {
  token: string;
  organizationId: string;
  snapshotId: string | null;
  onReauth: () => void;
}

const REMOVABLE_RELS = new Set<string>(['direct_role', 'member_of', 'group_role']);

function sameStringSet(a: string[], b: string[]): boolean {
  if (a.length !== b.length) return false;
  const setA = new Set(a);
  return b.every((item) => setA.has(item));
}

function getSafetyPresentation(safety: Outcome['safety']): {
  label: string;
  badgeClass: string;
  noticeClass: string;
} {
  if (safety === 'required_access_lost') {
    return {
      label: 'Unsafe — Required business access would be lost.',
      badgeClass: 'badge-high',
      noticeClass: 'notice-error',
    };
  }
  if (safety === 'declared_access_preserved') {
    return {
      label: 'Declared required access preserved',
      badgeClass: 'badge-healthy',
      noticeClass: 'notice-success',
    };
  }
  return {
    label: 'Unknown safety for one or more affected identities',
    badgeClass: 'badge-medium',
    noticeClass: 'notice-warn',
  };
}

export function SimulatorPage({ token, organizationId, snapshotId, onReauth }: SimulatorPageProps) {
  const [graph, setGraph] = useState<GraphResponse | null>(null);
  const [selectedEdges, setSelectedEdges] = useState<Change[]>([]);
  const [reqIdentity, setReqIdentity] = useState<string>('');
  const [reqRoles, setReqRoles] = useState<string[]>([]);
  const [requiredMap, setRequiredMap] = useState<Record<string, string[]>>({});
  const [saveFeedback, setSaveFeedback] = useState<string | null>(null);
  const [result, setResult] = useState<SimulationResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const submission = useLatest();
  const invalidate = () => {
    submission.cancel();
    setRunning(false);
    setResult(null);
    setError(null);
    setSaveFeedback(null);
  };

  const graphRequest = useLatest();
  useEffect(() => {
    const apiClient = createClient(graphRequest.begin());
    let active = true;
    setLoading(true);
    setError(null);
    setResult(null);
    setSaveFeedback(null);
    apiClient
      .graph(token, organizationId, snapshotId)
      .then((res) => {
        if (!active) return;
        setGraph(res);
        const firstIdentity = res.nodes.find((n) => n.type === 'human' || n.type === 'machine')?.id ?? '';
        setReqIdentity(firstIdentity);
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

  const removableEdges = useMemo(() => {
    if (!graph) return [];
    return graph.edges.filter((e) => REMOVABLE_RELS.has(e.relationship));
  }, [graph]);

  const identityNodes = useMemo(
    () => (graph ? graph.nodes.filter((n) => n.type === 'human' || n.type === 'machine') : []),
    [graph],
  );

  const effectiveRolesForSelectedIdentity = useMemo(() => {
    if (!graph || !reqIdentity) return [];
    const roleIds = new Set<string>();
    for (const e of graph.edges) {
      if (e.source === reqIdentity && (e.relationship === 'direct_role' || e.relationship === 'inherited_role')) {
        roleIds.add(e.target);
      }
    }
    return Array.from(roleIds).sort();
  }, [graph, reqIdentity]);

  const declarationState: 'saved' | 'updated' | 'unsaved' = useMemo(() => {
    if (!reqIdentity) return 'unsaved';
    const saved = requiredMap[reqIdentity];
    if (!saved) return 'unsaved';
    return sameStringSet(saved, reqRoles) ? 'saved' : 'updated';
  }, [reqIdentity, reqRoles, requiredMap]);

  const toggleEdge = (edge: { source: string; target: string; relationship: string }) => {
    invalidate();
    const rel = edge.relationship as RemovableRelationship;
    setSelectedEdges((prev) => {
      const exists = prev.some(
        (c) => c.source === edge.source && c.target === edge.target && c.relationship === rel,
      );
      if (exists) {
        return prev.filter(
          (c) => !(c.source === edge.source && c.target === edge.target && c.relationship === rel),
        );
      }
      if (prev.length >= 8) return prev;
      return [...prev, { source: edge.source, target: edge.target, relationship: rel }];
    });
  };

  const addRequiredDeclaration = () => {
    if (!reqIdentity) return;
    const saved = declaration(reqIdentity, reqRoles, true, () => window.confirm(emptyWarning));
    if (!saved) return;
    invalidate();
    const hadPrevious = Boolean(requiredMap[reqIdentity]);
    setRequiredMap((prev) => ({
      ...prev,
      ...saved,
    }));
    const identityLabel = resolveLabel(reqIdentity);
    setSaveFeedback(
      `${hadPrevious ? 'Updated' : 'Saved'} required-access declaration for ${identityLabel} (${reqRoles.length} role${reqRoles.length === 1 ? '' : 's'}).`,
    );
  };

  const clearDeclaration = () => {
    invalidate();
    setRequiredMap(previous => {
      const updated = { ...previous };
      delete updated[reqIdentity];
      return updated;
    });
    setReqRoles([]);
  };

  const runSimulation = async () => {
    if (selectedEdges.length === 0) return;
    const signal = submission.begin();
    const apiClient = createClient(signal);
    setResult(null);
    setRunning(true);
    setError(null);
    try {
      const res = await apiClient.simulate(token, organizationId, snapshotId, {
        changes: selectedEdges,
        required: requiredMap,
      });
      if (!signal.aborted) setResult(res);
    } catch (err) {
      if (!signal.aborted) setError(err);
    } finally {
      if (!signal.aborted) setRunning(false);
    }
  };

  if (loading) return <LoadingState label="Loading removable permission edges..." />;
  if (error && !graph) return <ErrorState error={error} onReauth={onReauth} />;
  if (!graph) return null;

  const safetyMeta = result ? getSafetyPresentation(result.result.safety) : null;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">What-If Counterfactual Simulator</h1>
          <p className="page-subtitle">
            Simulation-only: evaluates edge removals against published grants and declared required access without
            modifying Keycloak.
          </p>
        </div>
        <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
          <span className="badge badge-neutral">Read-Only Simulation</span>
          <button
            type="button"
            className="btn btn-primary"
            disabled={selectedEdges.length === 0 || running || declarationState === 'updated' || (declarationState === 'unsaved' && reqRoles.length > 0)}
            onClick={() => void runSimulation()}
          >
            {running ? 'Simulating...' : `Run Simulation (${selectedEdges.length}/8)`}
          </button>
        </div>
      </div>

      {Boolean(error) && (
        <div className="notice notice-error" style={{ marginBottom: '14px' }} role="alert">
          <span>{error instanceof Error ? error.message : 'Simulation request failed.'}</span>
        </div>
      )}

      <div className="two-col-grid" style={{ marginBottom: '16px' }}>
        <div className="panel">
          <div className="panel-header">
            <h3 className="panel-title">1. Select Removable Relationships (Max 8)</h3>
            <span className="badge badge-neutral">{selectedEdges.length} selected</span>
          </div>
          <div className="table-wrapper" style={{ maxBlockSize: '320px' }} tabIndex={0}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Select</th>
                  <th>Source</th>
                  <th>Relationship</th>
                  <th>Target</th>
                </tr>
              </thead>
              <tbody>
                {removableEdges.map((edge) => {
                  const checked = selectedEdges.some(
                    (c) =>
                      c.source === edge.source &&
                      c.target === edge.target &&
                      c.relationship === edge.relationship,
                  );
                  return (
                    <tr
                      key={edge.id}
                      tabIndex={0}
                      className={checked ? 'selected' : ''}
                      onClick={() => toggleEdge(edge)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault();
                          toggleEdge(edge);
                        }
                      }}
                    >
                      <td>
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => {}}
                          aria-label={`Select ${resolveLabel(edge.source)} ${edge.relationship} ${resolveLabel(edge.target)}`}
                        />
                      </td>
                      <td>{resolveLabel(edge.source)}</td>
                      <td>
                        <span className="badge badge-graph">{edge.relationship}</span>
                      </td>
                      <td>{resolveLabel(edge.target)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <h3 className="panel-title">2. Required-Access Declarations</h3>
              <InfoTooltip
                text="Declare which effective roles an identity must retain. Undeclared identities report unknown safety."
                label="Required access info"
              />
            </div>
            <span
              className={`badge ${
                declarationState === 'saved'
                  ? 'badge-healthy'
                  : declarationState === 'updated'
                    ? 'badge-medium'
                    : 'badge-neutral'
              }`}
            >
              {declarationState === 'saved'
                ? 'Saved'
                : declarationState === 'updated'
                  ? 'Updated (unsaved)'
                  : 'Unsaved'}
            </span>
          </div>

          <div style={{ display: 'grid', gap: '10px' }}>
            <label style={{ fontSize: '12px', color: 'var(--text-secondary)' }}>
              Identity
              <select
                className="select"
                style={{ marginTop: '4px' }}
                value={reqIdentity}
                onChange={(e) => {
                  invalidate();
                  setReqIdentity(e.target.value);
                  setReqRoles(requiredMap[e.target.value] ?? []);
                  setSaveFeedback(null);
                }}
              >
                {identityNodes.map((n) => (
                  <option key={n.id} value={n.id}>
                    {resolveLabel(n.id, n.type)} ({n.type})
                  </option>
                ))}
              </select>
            </label>

            <div style={{ fontSize: '12px', color: 'var(--text-secondary)' }}>
              Unsaved requirements are unknown. Save edits before running. Saving zero roles permits removal of all effective access.
              <br />Required Effective Roles ({effectiveRolesForSelectedIdentity.length} available)
              <div
                style={{
                  maxHeight: '140px',
                  overflowY: 'auto',
                  border: '1px solid var(--border)',
                  borderRadius: 'var(--radius-sm)',
                  padding: '8px',
                  marginTop: '4px',
                  display: 'grid',
                  gap: '4px',
                }}
              >
                {effectiveRolesForSelectedIdentity.map((roleId) => {
                  const checked = reqRoles.includes(roleId);
                  return (
                    <label key={roleId} style={{ display: 'flex', gap: '8px', alignItems: 'center', fontSize: '12px' }}>
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => {
                          invalidate();
                          setReqRoles((prev) =>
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

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px' }}>
              {requiredMap[reqIdentity] && (
                <button type="button" className="btn btn-sm" onClick={clearDeclaration}>Reset to unknown</button>
              )}
              <button type="button" disabled={!reqIdentity} className="btn btn-sm btn-primary" onClick={addRequiredDeclaration}>
                {requiredMap[reqIdentity] ? 'Update Requirement' : 'Save Requirement'}
              </button>
              <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
                {Object.keys(requiredMap).length} identities declared
              </span>
            </div>

            {saveFeedback && (
              <div className="notice notice-success" role="status" style={{ padding: '8px 10px', fontSize: '12px' }}>
                <span>{saveFeedback}</span>
              </div>
            )}
          </div>
        </div>
      </div>

      {result && safetyMeta && (
        <section className="panel" aria-label="Simulation outcome">
          <div className="panel-header">
            <h3 className="panel-title">Before &amp; After Simulation Outcome</h3>
            <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
              <span className={`badge ${safetyMeta.badgeClass}`}>{safetyMeta.label}</span>
              <span className="badge badge-neutral">
                Findings: {result.before_count} &rarr; {result.result.remaining_count}
              </span>
            </div>
          </div>

          <div className={`notice ${safetyMeta.noticeClass}`} style={{ marginBottom: '14px' }}>
            <span>
              <strong>Safety Evaluation:</strong> {safetyMeta.label}
              {result.result.affected.some(impact => requiredMap[impact.identity_id]?.length === 0) &&
                ' At least one affected identity has zero required roles. All its roles may be removed.'}
            </span>
          </div>

          <div className="two-col-grid">
            <div>
              <h4 style={{ margin: '0 0 8px', fontSize: '13px' }}>
                Before &amp; After Permission Comparison ({result.result.affected.length} affected)
              </h4>
              <div style={{ display: 'grid', gap: '10px' }}>
                {result.result.affected.map((impact) => {
                  const beforeRoles = impact.removed.length + impact.preserved.length;
                  const afterRoles = impact.preserved.length;
                  return (
                    <div key={impact.identity_id} className="panel" style={{ padding: '12px' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px', marginBottom: '8px' }}>
                        <div>
                          <div style={{ fontWeight: 600 }}>{resolveLabel(impact.identity_id)}</div>
                          <div className="mono" style={{ fontSize: '11px', color: 'var(--text-muted)' }}>
                            {impact.identity_id}
                          </div>
                        </div>
                        <span className="badge badge-neutral">
                          Roles: {beforeRoles} &rarr; {afterRoles}
                        </span>
                      </div>

                      <div className="two-col-grid" style={{ gap: '10px' }}>
                        <div
                          style={{
                            padding: '8px',
                            borderRadius: 'var(--radius-sm)',
                            backgroundColor: 'rgba(240, 82, 82, 0.06)',
                            border: '1px solid rgba(240, 82, 82, 0.2)',
                          }}
                        >
                          <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--risk-high)', marginBottom: '4px' }}>
                            Removed ({impact.removed.length})
                          </div>
                          {impact.removed.length === 0 ? (
                            <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>None</div>
                          ) : (
                            <ul style={{ margin: 0, paddingLeft: '16px', fontSize: '12px', color: 'var(--risk-high)' }}>
                              {impact.removed.map((r) => (
                                <li key={r}>{resolveLabel(r, 'role')}</li>
                              ))}
                            </ul>
                          )}
                        </div>

                        <div
                          style={{
                            padding: '8px',
                            borderRadius: 'var(--radius-sm)',
                            backgroundColor: 'rgba(52, 211, 153, 0.06)',
                            border: '1px solid rgba(52, 211, 153, 0.2)',
                          }}
                        >
                          <div style={{ fontSize: '11px', fontWeight: 600, color: 'var(--healthy)', marginBottom: '4px' }}>
                            Preserved ({impact.preserved.length})
                          </div>
                          {impact.preserved.length === 0 ? (
                            <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>None</div>
                          ) : (
                            <ul style={{ margin: 0, paddingLeft: '16px', fontSize: '12px', color: 'var(--healthy)' }}>
                              {impact.preserved.slice(0, 8).map((r) => (
                                <li key={r}>{resolveLabel(r, 'role')}</li>
                              ))}
                              {impact.preserved.length > 8 && (
                                <li style={{ color: 'var(--text-muted)' }}>+{impact.preserved.length - 8} more</li>
                              )}
                            </ul>
                          )}
                        </div>
                      </div>

                      <div style={{ fontSize: '12px', color: 'var(--text-secondary)', marginTop: '8px' }}>
                        Required Access Lost:{' '}
                        <span className="mono">
                          {impact.required_lost === null
                            ? 'Unknown (no requirement declared)'
                            : impact.required_lost.length === 0
                              ? 'None'
                              : impact.required_lost.map((r) => resolveLabel(r, 'role')).join(', ')}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <div>
              <h4 style={{ margin: '0 0 8px', fontSize: '13px' }}>
                Findings Delta: {result.before_count} &rarr; {result.result.remaining_count}
              </h4>
              <div style={{ display: 'grid', gap: '8px' }}>
                {result.result.resolved.map((f) => (
                  <div key={f.finding_id} className="notice notice-success">
                    <span className="badge badge-healthy">Resolved {f.rule_id}</span>
                    <span>{resolveLabel(f.identity_id, f.identity_type)}</span>
                  </div>
                ))}
                {result.result.introduced.map((f) => (
                  <div key={f.finding_id} className="notice notice-error">
                    <span className="badge badge-high">Introduced {f.rule_id}</span>
                    <span>{resolveLabel(f.identity_id, f.identity_type)}</span>
                  </div>
                ))}
                {result.result.resolved.length === 0 && result.result.introduced.length === 0 && (
                  <p style={{ margin: 0, fontSize: '13px', color: 'var(--text-muted)' }}>
                    No findings were resolved or newly introduced by these edge removals.
                  </p>
                )}
              </div>
            </div>
          </div>
        </section>
      )}
    </div>
  );
}
