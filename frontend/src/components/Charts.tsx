import type { HybridResponse, SnapshotItem } from '../types/api';
import { InfoTooltip } from './InfoTooltip';

function buildSmoothPath(points: Array<{ x: number; y: number }>): string {
  if (points.length === 0) return '';
  if (points.length === 1) return `M ${points[0].x} ${points[0].y}`;
  let d = `M ${points[0].x} ${points[0].y}`;
  for (let i = 0; i < points.length - 1; i += 1) {
    const p0 = points[i];
    const p1 = points[i + 1];
    const midX = (p0.x + p1.x) / 2;
    d += ` C ${midX} ${p0.y}, ${midX} ${p1.y}, ${p1.x} ${p1.y}`;
  }
  return d;
}

export function IdentityCompositionDonut({
  humans,
  machines,
}: {
  humans: number;
  machines: number;
}) {
  const total = humans + machines;
  const radius = 52;
  const circumference = 2 * Math.PI * radius;
  const humanRatio = total > 0 ? humans / total : 0;
  const machineRatio = total > 0 ? machines / total : 0;
  const humanLen = humanRatio * circumference;
  const machineLen = machineRatio * circumference;

  return (
    <div className="panel">
      <div className="panel-header">
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <h3 className="panel-title">Identity Composition</h3>
          <InfoTooltip
            text="Distribution of human user accounts versus machine service identities in the selected snapshot."
            label="Identity composition info"
          />
        </div>
        <span className="badge badge-neutral">{total} total</span>
      </div>

      {total === 0 ? (
        <div className="notice">
          <span>No human or machine identities were recorded in this snapshot.</span>
        </div>
      ) : (
        <div style={{ display: 'flex', alignItems: 'center', gap: '20px', flexWrap: 'wrap' }}>
          <svg
            width="136"
            height="136"
            viewBox="0 0 136 136"
            role="img"
            aria-label={`Identity composition: ${humans} human identities and ${machines} machine identities`}
            style={{ flexShrink: 0 }}
          >
            <circle cx="68" cy="68" r={radius} fill="none" stroke="#1E2733" strokeWidth="16" />
            {humans > 0 && (
              <circle
                cx="68"
                cy="68"
                r={radius}
                fill="none"
                stroke="#C6F65C"
                strokeWidth="16"
                strokeDasharray={`${humanLen} ${circumference}`}
                transform="rotate(-90 68 68)"
              />
            )}
            {machines > 0 && (
              <circle
                cx="68"
                cy="68"
                r={radius}
                fill="none"
                stroke="#8B7CFF"
                strokeWidth="16"
                strokeDasharray={`${machineLen} ${circumference}`}
                strokeDashoffset={-humanLen}
                transform="rotate(-90 68 68)"
              />
            )}
            <text
              x="68"
              y="65"
              textAnchor="middle"
              fill="#EEF2F7"
              fontSize="20"
              fontWeight="700"
              fontFamily="var(--font-display)"
            >
              {total}
            </text>
            <text x="68" y="83" textAnchor="middle" fill="#8A98AB" fontSize="10.5">
              Identities
            </text>
          </svg>

          <div style={{ flex: 1, minWidth: '170px', display: 'grid', gap: '10px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '13px' }}>
              <span className="legend-item">
                <span className="legend-swatch" style={{ backgroundColor: '#C6F65C' }} />
                <span>Human Identities</span>
              </span>
              <span className="mono" style={{ fontWeight: 600 }}>
                {humans} ({Math.round(humanRatio * 100)}%)
              </span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '13px' }}>
              <span className="legend-item">
                <span className="legend-swatch" style={{ backgroundColor: '#8B7CFF' }} />
                <span>Machine Identities</span>
              </span>
              <span className="mono" style={{ fontWeight: 600 }}>
                {machines} ({Math.round(machineRatio * 100)}%)
              </span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export function MlAgreementCard({
  hybrid,
  canViewRisks,
}: {
  hybrid: HybridResponse | null;
  canViewRisks: boolean;
}) {
  return (
    <div className="panel" style={{ borderColor: 'rgba(139, 124, 255, 0.28)' }}>
      <div className="panel-header">
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <h3 className="panel-title">Experimental ML Model Agreement</h3>
          <InfoTooltip
            text="Compares Isolation Forest and Local Outlier Factor (LOF) anomaly detectors. Experimental advisory only — separate from deterministic rule findings."
            label="ML model agreement info"
          />
        </div>
        <span className="badge badge-ml">Advisory Only</span>
      </div>

      {!canViewRisks ? (
        <div className="notice">
          <span>Requires the risks.view permission to inspect hybrid ML advisory signals.</span>
        </div>
      ) : !hybrid ? (
        <div className="notice">
          <span>Hybrid ML advisory data is not available for this snapshot.</span>
        </div>
      ) : hybrid.model_status !== 'available' || hybrid.identities.length === 0 ? (
        <div className="notice notice-ml">
          <span>
            Model status: <strong className="mono">{hybrid.model_status}</strong>.{' '}
            {hybrid.insufficient_data
              ? 'Snapshot has insufficient peer data (<40 identities or singleton cohort) for ML scoring.'
              : 'No ML agreement metrics were produced for this snapshot.'}
          </span>
        </div>
      ) : (
        (() => {
          const counts = {
            both_flagged: 0,
            split: 0,
            neither_flagged: 0,
            unavailable: 0,
          };
          for (const id of hybrid.identities) {
            if (id.agreement === 'both_flagged') counts.both_flagged += 1;
            else if (id.agreement === 'split') counts.split += 1;
            else if (id.agreement === 'neither_flagged') counts.neither_flagged += 1;
            else counts.unavailable += 1;
          }
          const total = hybrid.identities.length;
          const rows = [
            { label: 'Both Flagged (IF + LOF)', value: counts.both_flagged, color: '#F05252' },
            { label: 'Split Agreement (1 of 2)', value: counts.split, color: '#F2B84B' },
            { label: 'Neither Flagged (Normal)', value: counts.neither_flagged, color: '#34D399' },
            ...(counts.unavailable > 0
              ? [{ label: 'Unavailable', value: counts.unavailable, color: '#6C7A8D' }]
              : []),
          ];

          return (
            <div style={{ display: 'grid', gap: '12px' }}>
              <div
                style={{
                  display: 'flex',
                  height: '10px',
                  borderRadius: '999px',
                  overflow: 'hidden',
                  backgroundColor: 'var(--bg-canvas)',
                  border: '1px solid var(--border)',
                }}
                role="img"
                aria-label={`ML agreement across ${total} identities: ${counts.both_flagged} both flagged, ${counts.split} split, ${counts.neither_flagged} neither flagged`}
              >
                {rows.map((r) =>
                  r.value > 0 ? (
                    <div
                      key={r.label}
                      style={{
                        width: `${(r.value / total) * 100}%`,
                        backgroundColor: r.color,
                      }}
                      title={`${r.label}: ${r.value}`}
                    />
                  ) : null,
                )}
              </div>

              <div style={{ display: 'grid', gap: '8px' }}>
                {rows.map((r) => (
                  <div
                    key={r.label}
                    style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '12.5px' }}
                  >
                    <span className="legend-item">
                      <span className="legend-swatch" style={{ backgroundColor: r.color }} />
                      <span>{r.label}</span>
                    </span>
                    <span className="mono" style={{ fontWeight: 600 }}>
                      {r.value} ({Math.round((r.value / total) * 100)}%)
                    </span>
                  </div>
                ))}
              </div>

              {(hybrid.insufficient_data || hybrid.outside_synthetic_size_range) && (
                <div className="notice notice-ml" style={{ padding: '8px 10px', fontSize: '12px' }}>
                  <span>
                    {hybrid.insufficient_data
                      ? 'Data adequacy warning: fewer than 40 identities or singleton cohort. '
                      : ''}
                    {hybrid.outside_synthetic_size_range
                      ? `Identity count (${hybrid.identity_count}) is outside synthetic calibration range (40–60).`
                      : ''}
                  </span>
                </div>
              )}
            </div>
          );
        })()
      )}
    </div>
  );
}

export function SnapshotTrendChart({ snapshots }: { snapshots: SnapshotItem[] }) {
  if (snapshots.length < 2) {
    return (
      <div className="panel">
        <div className="panel-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <h3 className="panel-title">Snapshot History Trend</h3>
            <InfoTooltip
              text="Shows actual published snapshot counts over time. Trends are never interpolated or fabricated when fewer than 2 snapshots exist."
              label="Snapshot history info"
            />
          </div>
          <span className="badge badge-neutral">{snapshots.length} snapshot</span>
        </div>
        <div className="notice">
          <span>
            Historical time-series charts require at least 2 published snapshots. Currently{' '}
            <strong>{snapshots.length}</strong> snapshot is recorded—no historical series is fabricated.
          </span>
        </div>
      </div>
    );
  }

  const ordered = [...snapshots].reverse();
  const width = 620;
  const height = 210;
  const pad = { top: 18, right: 20, bottom: 28, left: 36 };
  const innerW = width - pad.left - pad.right;
  const innerH = height - pad.top - pad.bottom;

  const maxVal = Math.max(
    1,
    ...ordered.map((s) => Math.max(s.humans + s.services, s.roles, s.groups)),
  );

  const toCoords = (getter: (s: SnapshotItem) => number) =>
    ordered.map((s, idx) => ({
      x: pad.left + (idx / Math.max(1, ordered.length - 1)) * innerW,
      y: pad.top + innerH - (getter(s) / maxVal) * innerH,
      value: getter(s),
      label: new Date(s.published_at).toLocaleDateString(),
    }));

  const identitiesPts = toCoords((s) => s.humans + s.services);
  const rolesPts = toCoords((s) => s.roles);

  const identitiesLine = buildSmoothPath(identitiesPts);
  const rolesLine = buildSmoothPath(rolesPts);
  const baselineY = pad.top + innerH;
  const identitiesArea = `${identitiesLine} L ${identitiesPts[identitiesPts.length - 1].x} ${baselineY} L ${identitiesPts[0].x} ${baselineY} Z`;

  return (
    <div className="panel">
      <div className="panel-header">
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <h3 className="panel-title">Published Snapshot History</h3>
          <InfoTooltip
            text="Tracks actual identity and role counts across published immutable snapshots."
            label="Published snapshot history info"
          />
        </div>
        <span className="badge badge-graph">{ordered.length} snapshots</span>
      </div>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        style={{ width: '100%', height: 'auto', display: 'block' }}
        role="img"
        aria-label="Published snapshot history trend"
      >
        <defs>
          <linearGradient id="at-area-accent" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#C6F65C" stopOpacity="0.22" />
            <stop offset="100%" stopColor="#C6F65C" stopOpacity="0" />
          </linearGradient>
        </defs>
        {[0, 0.25, 0.5, 0.75, 1].map((t) => {
          const y = pad.top + t * innerH;
          const val = Math.round(maxVal * (1 - t));
          return (
            <g key={t}>
              <line
                x1={pad.left}
                y1={y}
                x2={width - pad.right}
                y2={y}
                stroke="#252E3A"
                strokeDasharray="3 4"
              />
              <text x={pad.left - 8} y={y + 4} textAnchor="end" fill="#8A98AB" fontSize="10">
                {val}
              </text>
            </g>
          );
        })}

        <path d={identitiesArea} fill="url(#at-area-accent)" />
        <path d={identitiesLine} fill="none" stroke="#C6F65C" strokeWidth="2.2" />
        <path d={rolesLine} fill="none" stroke="#8B7CFF" strokeWidth="2.2" />

        {identitiesPts.map((pt, i) => (
          <g key={i}>
            <circle cx={pt.x} cy={pt.y} r="3.5" fill="#C6F65C" />
            <text x={pt.x} y={height - 8} textAnchor="middle" fill="#8A98AB" fontSize="10">
              {pt.label}
            </text>
          </g>
        ))}
        {rolesPts.map((pt, i) => (
          <circle key={i} cx={pt.x} cy={pt.y} r="3.5" fill="#8B7CFF" />
        ))}
      </svg>

      <div style={{ display: 'flex', gap: '16px', marginTop: '8px', fontSize: '12px', color: 'var(--text-secondary)' }}>
        <span className="legend-item">
          <span className="legend-swatch" style={{ backgroundColor: '#C6F65C' }} />
          Identities (Humans + Machines)
        </span>
        <span className="legend-item">
          <span className="legend-swatch" style={{ backgroundColor: '#8B7CFF' }} />
          Roles
        </span>
      </div>
    </div>
  );
}

export function HorizontalBarList({
  title,
  items,
  tooltip,
  badge,
}: {
  title: string;
  items: Array<{ label: string; value: number; color: string }>;
  tooltip?: string;
  badge?: React.ReactNode;
}) {
  const max = Math.max(1, ...items.map((i) => i.value));

  return (
    <div className="panel">
      <div className="panel-header">
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <h3 className="panel-title">{title}</h3>
          {tooltip && <InfoTooltip text={tooltip} label={`${title} info`} />}
        </div>
        {badge}
      </div>
      <div style={{ display: 'grid', gap: '12px' }}>
        {items.map((item) => {
          const pct = Math.round((item.value / max) * 100);
          return (
            <div key={item.label} style={{ display: 'grid', gap: '5px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12.5px' }}>
                <span style={{ color: 'var(--text-secondary)' }}>{item.label}</span>
                <span className="mono" style={{ color: 'var(--text-primary)', fontWeight: 600 }}>
                  {item.value}
                </span>
              </div>
              <div
                style={{
                  height: '7px',
                  borderRadius: '999px',
                  backgroundColor: 'var(--bg-canvas)',
                  overflow: 'hidden',
                  border: '1px solid var(--border)',
                }}
              >
                <div
                  style={{
                    width: `${pct}%`,
                    height: '100%',
                    backgroundColor: item.color,
                    borderRadius: '999px',
                    transition: 'width 200ms ease',
                  }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
