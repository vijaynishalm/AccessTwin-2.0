import type { Permission } from '../types/api';
import { BrandLogo } from './BrandLogo';

export type PageId =
  | 'dashboard'
  | 'inventory'
  | 'graph'
  | 'risks'
  | 'simulator'
  | 'recommendations'
  | 'settings';

interface NavEntry {
  id: PageId;
  label: string;
  section: 'intelligence' | 'remediation' | 'system';
  requiredPermission?: Permission;
  requiresOrg?: boolean;
  icon: React.ReactNode;
}

const NAV_ITEMS: NavEntry[] = [
  {
    id: 'dashboard',
    label: 'Dashboard',
    section: 'intelligence',
    requiredPermission: 'identities.view',
    requiresOrg: true,
    icon: (
      <svg className="nav-item-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
        <rect x="3" y="3" width="8" height="8" rx="1.5" />
        <rect x="13" y="3" width="8" height="5" rx="1.5" />
        <rect x="13" y="10" width="8" height="11" rx="1.5" />
        <rect x="3" y="13" width="8" height="8" rx="1.5" />
      </svg>
    ),
  },
  {
    id: 'inventory',
    label: 'Inventory',
    section: 'intelligence',
    requiredPermission: 'identities.view',
    requiresOrg: true,
    icon: (
      <svg className="nav-item-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
        <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
        <circle cx="9" cy="7" r="4" />
        <path d="M22 21v-2a4 4 0 0 0-3-3.87" />
        <path d="M16 3.13a4 4 0 0 1 0 7.75" />
      </svg>
    ),
  },
  {
    id: 'graph',
    label: 'Identity Graph',
    section: 'intelligence',
    requiredPermission: 'identities.view',
    requiresOrg: true,
    icon: (
      <svg className="nav-item-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
        <circle cx="6" cy="6" r="3" />
        <circle cx="18" cy="7" r="3" />
        <circle cx="12" cy="18" r="3" />
        <path d="M8.6 7.4L15.3 7.2M7.5 8.6L10.6 15.4M16.5 9.6L13.5 15.4" />
      </svg>
    ),
  },
  {
    id: 'risks',
    label: 'Risk Intelligence',
    section: 'intelligence',
    requiredPermission: 'risks.view',
    requiresOrg: true,
    icon: (
      <svg className="nav-item-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
        <path d="M12 3l8 4v5c0 5-3.4 8.7-8 10-4.6-1.3-8-5-8-10V7l8-4z" />
        <path d="M12 8v4M12 16h.01" strokeLinecap="round" />
      </svg>
    ),
  },
  {
    id: 'simulator',
    label: 'What-If Simulator',
    section: 'remediation',
    requiredPermission: 'simulations.run',
    requiresOrg: true,
    icon: (
      <svg className="nav-item-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
        <path d="M4 17l6-6-6-6M12 19h8" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    ),
  },
  {
    id: 'recommendations',
    label: 'Recommendations',
    section: 'remediation',
    requiredPermission: 'remediation.recommend',
    requiresOrg: true,
    icon: (
      <svg className="nav-item-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
        <path d="M9 18h6M10 22h4" strokeLinecap="round" />
        <path d="M12 2a7 7 0 0 0-4 12.7c.6.5 1 1.2 1 2h6c0-.8.4-1.5 1-2A7 7 0 0 0 12 2z" />
      </svg>
    ),
  },
  {
    id: 'settings',
    label: 'Settings',
    section: 'system',
    icon: (
      <svg className="nav-item-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
        <circle cx="12" cy="12" r="3" />
        <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h.09a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v.09a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
      </svg>
    ),
  },
];

interface SidebarProps {
  currentPage: PageId;
  onSelectPage: (page: PageId) => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
  permissions: Permission[];
  organizationId: string | null;
}

export function Sidebar({
  currentPage,
  onSelectPage,
  collapsed,
  onToggleCollapse,
  permissions,
  organizationId,
}: SidebarProps) {
  const permSet = new Set(permissions);

  const renderSection = (section: NavEntry['section'], title: string) => {
    const items = NAV_ITEMS.filter((item) => item.section === section);
    return (
      <div key={section}>
        <div className="sidebar-section-label">{title}</div>
        {items.map((item) => {
          const missingPerm = item.requiredPermission && !permSet.has(item.requiredPermission);
          const missingOrg = item.requiresOrg && !organizationId;
          const disabled = Boolean(missingPerm || missingOrg);
          const lockReason = missingOrg
            ? 'Requires an organization-scoped role'
            : `Requires ${item.requiredPermission} permission`;

          return (
            <button
              key={item.id}
              type="button"
              className="nav-item"
              aria-current={currentPage === item.id ? 'page' : undefined}
              disabled={disabled}
              title={disabled ? `${item.label} — Locked (${lockReason})` : item.label}
              aria-label={disabled ? `${item.label} (Locked: ${lockReason})` : item.label}
              onClick={() => onSelectPage(item.id)}
            >
              {item.icon}
              <span className="nav-item-label">{item.label}</span>
              {disabled && (
                <span className="nav-item-lock" aria-hidden="true">
                  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <rect x="4" y="11" width="16" height="10" rx="2" />
                    <path d="M8 11V7a4 4 0 0 1 8 0v4" />
                  </svg>
                </span>
              )}
            </button>
          );
        })}
      </div>
    );
  };

  return (
    <aside className="sidebar" aria-label="Workspace sidebar">
      <div className="sidebar-header">
        <BrandLogo compact={collapsed} size="sm" />
        {!collapsed && (
          <button
            type="button"
            className="sidebar-toggle"
            onClick={onToggleCollapse}
            aria-label="Collapse sidebar"
            title="Collapse sidebar"
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M15 18l-6-6 6-6" />
            </svg>
          </button>
        )}
      </div>

      {collapsed && (
        <div style={{ display: 'flex', justifyContent: 'center', paddingTop: '8px' }}>
          <button
            type="button"
            className="sidebar-toggle"
            onClick={onToggleCollapse}
            aria-label="Expand sidebar"
            title="Expand sidebar"
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M9 18l6-6-6-6" />
            </svg>
          </button>
        </div>
      )}

      <nav className="sidebar-nav" aria-label="Primary">
        {renderSection('intelligence', 'Intelligence')}
        {renderSection('remediation', 'Counterfactual')}
        {renderSection('system', 'System')}
      </nav>

      <div className="sidebar-footer">
        {!collapsed && (
          <div style={{ fontSize: '11px', color: 'var(--text-muted)', padding: '2px 8px' }}>
            Simulation-only mode
          </div>
        )}
      </div>
    </aside>
  );
}
