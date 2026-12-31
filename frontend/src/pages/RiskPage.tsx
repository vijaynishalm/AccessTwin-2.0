import { useEffect, useState } from 'react';
import { useLatest } from '../api/useLatest';
import { createClient } from '../api/client';
import { InfoTooltip } from '../components/InfoTooltip';
import { EmptyState, ErrorState, LoadingState } from '../components/StateViews';
import type { Assessment, Finding, HybridIdentity, HybridResponse } from '../types/api';
import { formatEntityLabel } from '../utils/identityLabels';

interface RiskPageProps {
  token: string;
  organizationId: string;
  snapshotId: string | null;
  onReauth: () => void;
}

export function RiskPage({ token, organizationId, snapshotId, onReauth }: RiskPageProps) {
  const [tab, setTab] = useState<'rules' | 'hybrid'>('rules');
  const [rules, setRules] = useState<Assessment | null>(null);
  const [hybrid, setHybrid] = useState<HybridResponse | null>(null);
  const [selectedFinding, setSelectedFinding] = useState<Finding | null>(null);
  const [selectedHybrid, setSelectedHybrid] = useState<HybridIdentity | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  const request = useLatest();
  const load = async () => {
    const signal = request.begin();
    const apiClient = createClient(signal);
    setLoading(true);
    setError(null);
    try {
      const [r, h] = await Promise.all([
        apiClient.risks(token, organizationId, snapshotId),
        apiClient.hybridRisks(token, organizationId, snapshotId),
      ]);
      if (signal.aborted) return;
      setRules(r);
      setHybrid(h);
      setSelectedFinding(r.findings[0] ?? null);
      setSelectedHybrid(h.identities[0] ?? null);
    } catch (err) {
      if (!signal.aborted) setError(err);
    } finally {
      if (!signal.aborted) setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, [token, organizationId, snapshotId]);

  if (loading) return <LoadingState label="Evaluating rule-based and hybrid ML signals..." />;
  if (error) return <ErrorState error={error} onRetry={() => void load()} onReauth={onReauth} />;
  if (!rules || !hybrid) return null;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Risk Intelligence</h1>
          <p className="page-subtitle">
            Policy <span className="mono">{rules.policy_version}</span> &middot; Evaluated rules:{' '}
            <span className="mono">{rules.evaluated_rules.join(', ')}</span>
          </p>
        </div>
        <button type="button" className="btn btn-sm" onClick={() => void load()}>
          Re-evaluate
        </button>
      </div>

      <div className="tabs" role="tablist" aria-label="Risk analysis views">
        <button
          type="button"
          role="tab"
          className="tab-btn"
          aria-selected={tab === 'rules'}
          onClick={() => setTab('rules')}
        >
          Rule-Based Findings ({rules.findings.length})
        </button>
        <button
          type="button"
          role="tab"
          className="tab-btn"
          aria-selected={tab === 'hybrid'}
          onClick={() => setTab('hybrid')}
        >
          Hybrid ML Advisory ({hybrid.identities.length})
        </button>
      </div>

      {tab === 'rules' ? (
        rules.findings.length === 0 ? (
          <EmptyState
            title="Zero rule-based findings"
            description="No identities triggered R001–R005 under the active server-owned policy."
          />
        ) : (
          <div className="split-workspace">
            <div className="table-wrapper" tabIndex={0} role="region" aria-label="Rule-based security findings">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Rule</th>
                    <th>Severity</th>
                    <th>Identity</th>
                    <th>Type</th>
                    <th>Evidence</th>
                  </tr>
                </thead>
                <tbody>
                  {rules.findings.map((f) => {
                    const displayIdentity = formatEntityLabel(
                      f.identity_id,
                      f.evidence.service_client_id,
                      f.identity_type,
                    );
                    return (
                      <tr
                        key={f.finding_id}
                        tabIndex={0}
                        aria-selected={selectedFinding?.finding_id === f.finding_id}
                        className={selectedFinding?.finding_id === f.finding_id ? 'selected' : ''}
                        onClick={() => setSelectedFinding(f)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            setSelectedFinding(f);
                          }
                        }}
                      >
                        <td className="mono">{f.rule_id}</td>
                        <td>
                          <span className={`badge badge-${f.severity}`}>{f.severity}</span>
                        </td>
                        <td>{displayIdentity}</td>
                        <td>{f.identity_type}</td>
                        <td>{f.evidence.count} roles</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <aside className="panel" aria-label="Finding evidence details">
              <div className="panel-header">
                <h3 className="panel-title">Finding Evidence</h3>
                {selectedFinding && (
                  <span className={`badge badge-${selectedFinding.severity}`}>{selectedFinding.rule_id}</span>
                )}
              </div>
              {selectedFinding ? (
                <div style={{ display: 'grid', gap: '12px' }}>
                  <p style={{ margin: 0, fontSize: '13px' }}>{selectedFinding.explanation}</p>
                  <div className="notice">
                    <span>
                      <strong>Recommended action:</strong> {selectedFinding.recommended_action}
                    </span>
                  </div>
                  <dl className="kv-list">
                    <div className="kv-row">
                      <dt className="kv-key">Identity</dt>
                      <dd className="kv-val mono">{selectedFinding.identity_id}</dd>
                    </div>
                    <div className="kv-row">
                      <dt className="kv-key">Account Enabled</dt>
                      <dd className="kv-val">{selectedFinding.evidence.enabled ? 'Yes' : 'No'}</dd>
                    </div>
                    {selectedFinding.evidence.service_client_id && (
                      <div className="kv-row">
                        <dt className="kv-key">Service Client</dt>
                        <dd className="kv-val mono">{selectedFinding.evidence.service_client_id}</dd>
                      </div>
                    )}
                  </dl>
                  <div>
                    <div style={{ fontSize: '12px', fontWeight: 600, marginBottom: '6px' }}>
                      Role Evidence ({selectedFinding.evidence.roles.length})
                    </div>
                    <div style={{ display: 'grid', gap: '6px', maxHeight: '240px', overflowY: 'auto' }}>
                      {selectedFinding.evidence.roles.map((r) => (
                        <div key={r.role_id} className="panel" style={{ padding: '8px' }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', gap: '8px' }}>
                            <span className="mono" style={{ fontSize: '12px' }}>
                              {r.client ? `${r.client}:${r.name}` : r.name}
                            </span>
                            <span
                              className={`badge ${
                                r.privilege_status === 'unapproved'
                                  ? 'badge-high'
                                  : r.privilege_status === 'approved'
                                    ? 'badge-healthy'
                                    : 'badge-neutral'
                              }`}
                            >
                              {r.privilege_status}
                            </span>
                          </div>
                          <div style={{ fontSize: '11px', color: 'var(--text-muted)', marginTop: '4px' }}>
                            {r.scope} &middot; {r.direct ? 'direct' : ''}
                            {r.direct && r.inherited ? ' + ' : ''}
                            {r.inherited ? 'inherited' : ''}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              ) : (
                <p style={{ margin: 0, color: 'var(--text-muted)' }}>Select a finding to inspect role evidence.</p>
              )}
            </aside>
          </div>
        )
      ) : (
        <div style={{ display: 'grid', gap: '14px' }}>
          <div className="notice notice-ml">
            <div>
              <strong>Experimental Hybrid ML Advisory ({hybrid.model_version})</strong> —{' '}
              <span>
                Model status: <strong className="mono">{hybrid.model_status}</strong>.{' '}
                {hybrid.insufficient_data &&
                  'Data adequacy warning: snapshot has fewer than 40 identities or a singleton peer cohort. '}
                {hybrid.outside_synthetic_size_range &&
                  `Identity count (${hybrid.identity_count}) is outside the synthetic calibration range (40–60). `}
                ML signals are advisory only and separate from deterministic rule findings.
              </span>
            </div>
          </div>

          <div className="split-workspace">
            <div className="table-wrapper" tabIndex={0} role="region" aria-label="Hybrid ML identity signals">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Identity</th>
                    <th>Peers</th>
                    <th>Out-of-Range</th>
                    <th>Agreement</th>
                    <th>Advisory</th>
                  </tr>
                </thead>
                <tbody>
                  {hybrid.identities.map((item) => {
                    const displayIdentity = formatEntityLabel(item.identity_id);
                    return (
                      <tr
                        key={item.identity_id}
                        tabIndex={0}
                        aria-selected={selectedHybrid?.identity_id === item.identity_id}
                        className={selectedHybrid?.identity_id === item.identity_id ? 'selected' : ''}
                        onClick={() => setSelectedHybrid(item)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            setSelectedHybrid(item);
                          }
                        }}
                      >
                        <td>{displayIdentity}</td>
                        <td className="mono">{item.same_kind_peers}</td>
                        <td>{item.outside_normal_range.length}</td>
                        <td>
                          <span
                            className={`badge ${
                              item.agreement === 'both_flagged'
                                ? 'badge-high'
                                : item.agreement === 'split'
                                  ? 'badge-medium'
                                  : 'badge-neutral'
                            }`}
                          >
                            {item.agreement ?? 'unavailable'}
                          </span>
                        </td>
                        <td>
                          <span className={`badge ${item.advisory_review ? 'badge-ml' : 'badge-neutral'}`}>
                            {item.advisory_review === null ? 'N/A' : item.advisory_review ? 'Review' : 'Normal'}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <aside className="panel" aria-label="Hybrid ML feature inspection">
              <div className="panel-header">
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <h3 className="panel-title">ML Signal Details</h3>
                  <InfoTooltip text="Experimental Isolation Forest and LOF anomaly signals. Advisory only — never alters deterministic rule findings." />
                </div>
                <span className="badge badge-ml">{hybrid.experimental ? 'Experimental' : 'Production'}</span>
              </div>
              {selectedHybrid ? (
                <div style={{ display: 'grid', gap: '12px' }}>
                  <div className="mono" style={{ fontSize: '12px' }}>
                    {selectedHybrid.identity_id}
                  </div>
                  <dl className="kv-list">
                    <div className="kv-row">
                      <dt className="kv-key">Isolation Forest</dt>
                      <dd className="kv-val mono">
                        {selectedHybrid.isolation_forest
                          ? `${selectedHybrid.isolation_forest.score.toFixed(4)} (thr ${selectedHybrid.isolation_forest.threshold.toFixed(4)})`
                          : 'Unavailable'}
                      </dd>
                    </div>
                    <div className="kv-row">
                      <dt className="kv-key">LOF Detector</dt>
                      <dd className="kv-val mono">
                        {selectedHybrid.lof
                          ? `${selectedHybrid.lof.score.toFixed(4)} (thr ${selectedHybrid.lof.threshold.toFixed(4)})`
                          : 'Unavailable'}
                      </dd>
                    </div>
                    <div className="kv-row">
                      <dt className="kv-key">Outside Normal Range</dt>
                      <dd className="kv-val mono">
                        {selectedHybrid.outside_normal_range.length > 0
                          ? selectedHybrid.outside_normal_range.join(', ')
                          : 'None'}
                      </dd>
                    </div>
                  </dl>
                  <div>
                    <div style={{ fontSize: '12px', fontWeight: 600, marginBottom: '6px' }}>Extracted Features</div>
                    <dl className="kv-list" style={{ maxHeight: '220px', overflowY: 'auto' }}>
                      {Object.entries(selectedHybrid.features).map(([k, v]) => (
                        <div className="kv-row" key={k}>
                          <dt className="kv-key mono">{k}</dt>
                          <dd className="kv-val mono">{v}</dd>
                        </div>
                      ))}
                    </dl>
                  </div>
                </div>
              ) : (
                <p style={{ margin: 0, color: 'var(--text-muted)' }}>Select an identity to inspect ML features.</p>
              )}
            </aside>
          </div>
        </div>
      )}
    </div>
  );
}
