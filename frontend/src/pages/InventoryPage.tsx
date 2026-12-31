import { useEffect, useMemo, useState } from 'react';
import { useLatest } from '../api/useLatest';
import { createClient } from '../api/client';
import { EmptyState, ErrorState, LoadingState } from '../components/StateViews';
import type { ClientItem, GroupItem, IdentityItem, RoleItem } from '../types/api';
import { formatEntityLabel } from '../utils/identityLabels';

type InventoryTab = 'humans' | 'machines' | 'groups' | 'roles' | 'clients';

interface InventoryPageProps {
  token: string;
  organizationId: string;
  snapshotId: string | null;
  onReauth: () => void;
}

const PAGE_SIZE = 25;

export function InventoryPage({ token, organizationId, snapshotId, onReauth }: InventoryPageProps) {
  const [tab, setTab] = useState<InventoryTab>('humans');
  const [offset, setOffset] = useState(0);
  const [query, setQuery] = useState('');
  const [hasMore, setHasMore] = useState(false);
  const [activeSnapshot, setActiveSnapshot] = useState<string | null>(null);
  const [items, setItems] = useState<Array<IdentityItem | GroupItem | RoleItem | ClientItem>>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  const request = useLatest();
  const load = async () => {
    const signal = request.begin();
    const apiClient = createClient(signal);
    setLoading(true);
    setError(null);
    try {
      const resource = tab === 'humans' || tab === 'machines' ? 'identities' : tab;
      const res = await apiClient[resource](token, organizationId, snapshotId, offset, PAGE_SIZE);
      if (signal.aborted) return;
      setItems(res.items);
      setHasMore(res.has_more);
      setActiveSnapshot(res.snapshot_id);
      setSelectedId(null);
    } catch (err) {
      if (!signal.aborted) setError(err);
    } finally {
      if (!signal.aborted) setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, [token, organizationId, snapshotId, tab, offset]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return items.filter((item) => {
      if (tab === 'humans') {
        const idItem = item as IdentityItem;
        if (idItem.service_client_id !== null) return false;
      }
      if (tab === 'machines') {
        const idItem = item as IdentityItem;
        if (idItem.service_client_id === null) return false;
      }
      if (!q) return true;
      return JSON.stringify(item).toLowerCase().includes(q);
    });
  }, [items, query, tab]);

  const selectedItem = filtered.find((i) => i.id === selectedId) ?? null;

  const changeTab = (next: InventoryTab) => {
    if (tab !== next || offset !== 0) {
      request.cancel();
      setLoading(true);
    }
    setTab(next);
    setOffset(0);
    setQuery('');
    setSelectedId(null);
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Identity Inventory</h1>
          <p className="page-subtitle">
            Filters apply only to this page. Humans and machines share pagination. Snapshot {activeSnapshot ? `(${activeSnapshot})` : ''}
          </p>
        </div>
        <div style={{ display: 'flex', gap: '8px', alignItems: 'center', minWidth: '260px' }}>
          <input
            type="search"
            className="input"
            placeholder="Filter current page..."
            aria-label="Filter this inventory page"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
      </div>

      <div className="tabs" role="tablist" aria-label="Inventory entity types">
        {(
          [
            ['humans', 'Human Identities'],
            ['machines', 'Machine Identities'],
            ['groups', 'Groups'],
            ['roles', 'Roles'],
            ['clients', 'Clients'],
          ] as Array<[InventoryTab, string]>
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            className="tab-btn"
            aria-selected={tab === id}
            onClick={() => changeTab(id)}
          >
            {label}
          </button>
        ))}
      </div>

      {loading ? (
        <LoadingState label="Loading inventory page..." />
      ) : error ? (
        <ErrorState error={error} onRetry={() => void load()} onReauth={onReauth} />
      ) : filtered.length === 0 ? (
        <EmptyState
          title="No matches on this page"
          description="Other pages may contain matching records. Use Previous or Next to continue."
        />
      ) : (
        <div className="split-workspace">
          <div>
            <div className="table-wrapper" tabIndex={0} role="region" aria-label="Inventory records table">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Label / Pseudonym</th>
                    <th>{tab === 'humans' || tab === 'machines' ? 'Status' : 'Scope / Parent'}</th>
                    <th>Short ID</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((row) => {
                    const isIdentity = tab === 'humans' || tab === 'machines';
                    const idRow = row as IdentityItem;
                    const groupRow = row as GroupItem;
                    const roleRow = row as RoleItem;
                    const clientRow = row as ClientItem;

                    const kind =
                      tab === 'humans'
                        ? 'human'
                        : tab === 'machines'
                          ? 'machine'
                          : tab === 'groups'
                            ? 'group'
                            : tab === 'roles'
                              ? 'role'
                              : 'client';

                    const approved = isIdentity
                      ? idRow.display_label ?? idRow.service_client_id
                      : groupRow.name ?? roleRow.name ?? clientRow.name;
                    const primaryLabel = formatEntityLabel(row.id, approved, kind);

                    return (
                      <tr
                        key={row.id}
                        tabIndex={0}
                        aria-selected={selectedId === row.id}
                        className={selectedId === row.id ? 'selected' : ''}
                        onClick={() => setSelectedId(row.id)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            setSelectedId(row.id);
                          }
                        }}
                      >
                        <td style={{ fontWeight: 500 }}>{primaryLabel}</td>
                        <td>
                          {isIdentity ? (
                            <span className={`badge ${idRow.enabled ? 'badge-healthy' : 'badge-medium'}`}>
                              {idRow.enabled ? 'Enabled' : 'Disabled'}
                            </span>
                          ) : tab === 'groups' ? (
                            <span className="mono">
                              {groupRow.parent_id ? formatEntityLabel(groupRow.parent_id, null, 'group') : 'Root group'}
                            </span>
                          ) : tab === 'roles' ? (
                            <span className="mono">
                              {roleRow.client_id ? formatEntityLabel(roleRow.client_id, null, 'client') : 'Realm role'}
                            </span>
                          ) : (
                            <span className="badge badge-neutral">OIDC Client</span>
                          )}
                        </td>
                        <td className="mono" style={{ color: 'var(--text-muted)' }}>
                          {row.id.length > 14 ? `${row.id.slice(0, 8)}...` : row.id}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>


          </div>

          <aside className="panel" aria-label="Selected record details">
            <div className="panel-header">
              <h3 className="panel-title">Record Details</h3>
            </div>
            {selectedItem ? (
              <dl className="kv-list">
                {Object.entries(selectedItem).map(([k, v]) => (
                  <div className="kv-row" key={k}>
                    <dt className="kv-key">{k}</dt>
                    <dd className="kv-val mono">{v === null ? 'null' : String(v)}</dd>
                  </div>
                ))}
              </dl>
            ) : (
              <p style={{ margin: 0, fontSize: '13px', color: 'var(--text-muted)' }}>
                Select a row in the table to inspect its snapshot attributes.
              </p>
            )}
          </aside>
        </div>
      )}
      {!loading && error === null && (
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '12px' }}>
          <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
            Offset {offset} &middot; Showing {filtered.length} rows
          </span>
          <div style={{ display: 'flex', gap: '8px' }}>
            <button
              type="button"
              className="btn btn-sm"
              disabled={offset === 0}
              onClick={() => { setLoading(true); setOffset(Math.max(0, offset - PAGE_SIZE)); }}
            >
              Previous
            </button>
            <button
              type="button"
              className="btn btn-sm"
              disabled={!hasMore}
              onClick={() => { setLoading(true); setOffset(offset + PAGE_SIZE); }}
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
