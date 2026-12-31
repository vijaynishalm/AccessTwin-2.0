import type { Permission, SnapshotItem } from '../types/api';
import type { PageId } from './Sidebar';

interface TopBarProps {
  organizationId: string | null;
  subject: string;
  permissions: Permission[];
  snapshots: SnapshotItem[];
  selectedSnapshotId: string | null;
  onSelectSnapshot: (snapshotId: string) => void;
  onOpenSettings: () => void;
  currentPage: PageId;
}

function inferRoleLabel(permissions: Permission[]): string {
  const set = new Set(permissions);
  if (set.has('organizations.manage')) return 'platform-admin';
  if (set.has('remediation.approve')) return 'organization-admin';
  if (set.has('simulations.run')) return 'security-analyst';
  if (set.has('identities.view')) return 'auditor';
  return 'authenticated';
}

export function TopBar({
  organizationId,
  subject,
  permissions,
  snapshots,
  selectedSnapshotId,
  onSelectSnapshot,
  onOpenSettings,
}: TopBarProps) {
  const roleLabel = inferRoleLabel(permissions);
  const shortOrg = organizationId ? `${organizationId.slice(0, 8)}...` : 'Platform Scope';
  const initials = subject.slice(0, 2).toUpperCase();

  return (
    <header className="topbar">
      <div className="topbar-left">
        <div className="topbar-org-pill" title={organizationId ?? 'No organization scope'}>
          <span className={`status-dot ${organizationId ? '' : 'warn'}`} />
          <span>Org:</span>
          <span className="mono" style={{ color: 'var(--text-primary)' }}>
            {shortOrg}
          </span>
        </div>

        {snapshots.length > 0 && (
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: '8px', fontSize: '12px', color: 'var(--text-secondary)' }}>
            <span>Snapshot</span>
            <select
              className="snapshot-select"
              aria-label="Active identity snapshot"
              value={selectedSnapshotId ?? ''}
              onChange={(e) => onSelectSnapshot(e.target.value)}
            >
              {snapshots.map((snap, idx) => (
                <option key={snap.snapshot_id} value={snap.snapshot_id}>
                  {idx === 0 ? 'Latest — ' : ''}
                  {new Date(snap.published_at).toLocaleString()} ({snap.humans}H / {snap.services}M)
                </option>
              ))}
            </select>
          </label>
        )}
      </div>

      <div className="topbar-right">
        <span className="badge badge-neutral">{roleLabel}</span>
        <button
          type="button"
          className="account-chip"
          onClick={onOpenSettings}
          title={`Signed in as ${subject}`}
        >
          <span className="account-avatar">{initials}</span>
          <span className="mono" style={{ maxWidth: '140px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
            {subject}
          </span>
        </button>
      </div>
    </header>
  );
}
