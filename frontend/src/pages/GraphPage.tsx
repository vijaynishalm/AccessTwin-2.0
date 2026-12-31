import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useLatest } from '../api/useLatest';
import { createClient } from '../api/client';
import { EmptyState, ErrorState, LoadingState } from '../components/StateViews';
import type { EntityType, GraphEdge, GraphResponse } from '../types/api';
import { computeDistributedGraphLayout } from '../utils/graphLayout';
import { formatEntityLabel } from '../utils/identityLabels';

interface GraphPageProps {
  token: string;
  organizationId: string;
  snapshotId: string | null;
  onReauth: () => void;
}

const ENTITY_COLORS: Record<EntityType, string> = {
  human: '#C6F65C',
  machine: '#8B7CFF',
  group: '#38BDF8',
  role: '#F2B84B',
  client: '#34D399',
};

const ENTITY_ORDER: EntityType[] = ['human', 'machine', 'group', 'role', 'client'];

const REL_COLORS: Record<string, string> = {
  direct_role: '#C6F65C',
  inherited_role: '#8B7CFF',
  member_of: '#38BDF8',
  group_role: '#F2B84B',
  belongs_to_client: '#34D399',
};

function getRelationshipColor(rel: string): string {
  return REL_COLORS[rel] ?? '#94A3B8';
}

export function GraphPage({ token, organizationId, snapshotId, onReauth }: GraphPageProps) {
  const [data, setData] = useState<GraphResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  const [enabledTypes, setEnabledTypes] = useState<Record<EntityType, boolean>>({
    human: true,
    machine: true,
    group: true,
    role: true,
    client: true,
  });
  const [relFilter, setRelFilter] = useState<string>('all');
  const [search, setSearch] = useState('');
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null);
  const [isFullscreen, setIsFullscreen] = useState(false);

  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const containerRef = useRef<HTMLDivElement | null>(null);
  const dragRef = useRef<{ active: boolean; startX: number; startY: number; origX: number; origY: number }>({
    active: false,
    startX: 0,
    startY: 0,
    origX: 0,
    origY: 0,
  });

  const request = useLatest();
  const load = async () => {
    const signal = request.begin();
    const apiClient = createClient(signal);
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.graph(token, organizationId, snapshotId);
      if (signal.aborted) return;
      setData(res);
      setSelectedNodeId(null);
      setSelectedEdgeId(null);
    } catch (err) {
      if (!signal.aborted) setError(err);
    } finally {
      if (!signal.aborted) setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, [token, organizationId, snapshotId]);

  useEffect(() => {
    const onFsChange = () => {
      setIsFullscreen(Boolean(document.fullscreenElement));
    };
    document.addEventListener('fullscreenchange', onFsChange);
    return () => document.removeEventListener('fullscreenchange', onFsChange);
  }, []);

  const layout = useMemo(() => {
    if (!data) return { positions: new Map<string, { x: number; y: number }>(), width: 1120, height: 720 };
    return computeDistributedGraphLayout(data.nodes, data.edges);
  }, [data]);

  const visibleNodes = useMemo(() => {
    if (!data) return [];
    const q = search.trim().toLowerCase();
    return data.nodes.filter((n) => {
      if (!enabledTypes[n.type]) return false;
      if (q) {
        const display = formatEntityLabel(n.id, n.label, n.type).toLowerCase();
        if (!display.includes(q) && !n.label.toLowerCase().includes(q) && !n.id.toLowerCase().includes(q)) {
          return false;
        }
      }
      return true;
    });
  }, [data, enabledTypes, search]);

  const visibleNodeIds = useMemo(() => new Set(visibleNodes.map((n) => n.id)), [visibleNodes]);

  const visibleEdges = useMemo(() => {
    if (!data) return [];
    return data.edges.filter((e) => {
      if (!visibleNodeIds.has(e.source) || !visibleNodeIds.has(e.target)) return false;
      if (relFilter !== 'all' && e.relationship !== relFilter) return false;
      return true;
    });
  }, [data, visibleNodeIds, relFilter]);

  const fitToScreen = useCallback(() => {
    if (visibleNodes.length === 0) {
      setZoom(1);
      setPan({ x: 0, y: 0 });
      return;
    }

    let minX = Infinity;
    let maxX = -Infinity;
    let minY = Infinity;
    let maxY = -Infinity;
    for (const n of visibleNodes) {
      const p = layout.positions.get(n.id);
      if (!p) continue;
      if (p.x < minX) minX = p.x;
      if (p.x > maxX) maxX = p.x;
      if (p.y < minY) minY = p.y;
      if (p.y > maxY) maxY = p.y;
    }

    if (!Number.isFinite(minX)) {
      setZoom(1);
      setPan({ x: 0, y: 0 });
      return;
    }

    const boxW = Math.max(120, maxX - minX + 120);
    const boxH = Math.max(120, maxY - minY + 120);
    const scaleX = layout.width / boxW;
    const scaleY = layout.height / boxH;
    const nextZoom = Math.min(2.2, Math.max(0.45, Math.min(scaleX, scaleY) * 0.92));

    const centerX = (minX + maxX) / 2;
    const centerY = (minY + maxY) / 2;
    setZoom(Number(nextZoom.toFixed(2)));
    setPan({
      x: layout.width / 2 - centerX * nextZoom,
      y: layout.height / 2 - centerY * nextZoom,
    });
  }, [visibleNodes, layout]);

  useEffect(() => {
    if (data && data.nodes.length > 0) {
      fitToScreen();
    }
  }, [data, fitToScreen]);

  const toggleFullscreen = async () => {
    const el = containerRef.current;
    if (!el) return;
    try {
      if (document.fullscreenElement) {
        await document.exitFullscreen();
      } else if (el.requestFullscreen) {
        await el.requestFullscreen();
      }
    } catch {
      // Ignore fullscreen denial in restricted environments
    }
  };

  const highlightSet = useMemo(() => {
    const nodeIds = new Set<string>();
    const edgeIds = new Set<string>();
    if (selectedNodeId) {
      nodeIds.add(selectedNodeId);
      for (const e of visibleEdges) {
        if (e.source === selectedNodeId || e.target === selectedNodeId) {
          edgeIds.add(e.id);
          nodeIds.add(e.source);
          nodeIds.add(e.target);
        }
      }
    } else if (selectedEdgeId) {
      const edge = visibleEdges.find((e) => e.id === selectedEdgeId);
      if (edge) {
        edgeIds.add(edge.id);
        nodeIds.add(edge.source);
        nodeIds.add(edge.target);
      }
    }
    return { nodeIds, edgeIds, active: Boolean(selectedNodeId || selectedEdgeId) };
  }, [selectedNodeId, selectedEdgeId, visibleEdges]);

  if (loading) return <LoadingState label="Building interactive identity graph..." />;
  if (error) return <ErrorState error={error} onRetry={() => void load()} onReauth={onReauth} />;
  if (!data || data.nodes.length === 0) {
    return (
      <EmptyState
        title="No graph data available"
        description="No nodes or edges were found for the selected snapshot."
      />
    );
  }

  const relationships = Object.keys(data.metrics.edges_by_relationship);
  const nodeById = new Map(data.nodes.map((n) => [n.id, n]));
  const selectedNode = data.nodes.find((n) => n.id === selectedNodeId) ?? null;
  const selectedEdge: GraphEdge | null = data.edges.find((e) => e.id === selectedEdgeId) ?? null;
  const connectedEdges = selectedNode
    ? data.edges.filter((e) => e.source === selectedNode.id || e.target === selectedNode.id)
    : [];

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Identity Graph</h1>
          <p className="page-subtitle">
            {data.metrics.total_nodes} nodes &middot; {data.metrics.total_edges} edges &middot;{' '}
            {data.metrics.weakly_connected_components} connected components
          </p>
        </div>

        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', alignItems: 'center' }}>
          <input
            type="search"
            className="input"
            style={{ width: '210px' }}
            placeholder="Search nodes..."
            aria-label="Search graph nodes"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <select
            className="select"
            style={{ width: '195px' }}
            aria-label="Filter by relationship"
            value={relFilter}
            onChange={(e) => setRelFilter(e.target.value)}
          >
            <option value="all">All relationships</option>
            {relationships.map((rel) => (
              <option key={rel} value={rel}>
                {rel} ({data.metrics.edges_by_relationship[rel]})
              </option>
            ))}
          </select>
        </div>
      </div>

      <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginBottom: '12px' }}>
        {ENTITY_ORDER.map((type) => (
          <button
            key={type}
            type="button"
            className="btn btn-sm"
            aria-pressed={enabledTypes[type]}
            style={{
              borderColor: enabledTypes[type] ? ENTITY_COLORS[type] : 'var(--border)',
              opacity: enabledTypes[type] ? 1 : 0.45,
            }}
            onClick={() => setEnabledTypes((prev) => ({ ...prev, [type]: !prev[type] }))}
          >
            <span className="legend-swatch" style={{ backgroundColor: ENTITY_COLORS[type] }} />
            <span style={{ textTransform: 'capitalize' }}>{type}</span>
            <span className="mono">({data.metrics.nodes_by_type[type] ?? 0})</span>
          </button>
        ))}
        {(selectedNodeId || selectedEdgeId) && (
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => {
              setSelectedNodeId(null);
              setSelectedEdgeId(null);
            }}
          >
            Clear selection
          </button>
        )}
      </div>

      <div className="split-workspace">
        <div
          ref={containerRef}
          className="graph-canvas-wrap"
          onWheel={(e) => {
            e.preventDefault();
            const delta = e.deltaY < 0 ? 1.12 : 0.89;
            setZoom((z) => Math.min(3.5, Math.max(0.35, Number((z * delta).toFixed(2)))));
          }}
          onPointerDown={(e) => {
            if ((e.target as HTMLElement).dataset.interactive === 'true') return;
            dragRef.current = {
              active: true,
              startX: e.clientX,
              startY: e.clientY,
              origX: pan.x,
              origY: pan.y,
            };
          }}
          onPointerMove={(e) => {
            if (!dragRef.current.active) return;
            setPan({
              x: dragRef.current.origX + (e.clientX - dragRef.current.startX),
              y: dragRef.current.origY + (e.clientY - dragRef.current.startY),
            });
          }}
          onPointerUp={() => {
            dragRef.current.active = false;
          }}
          onPointerLeave={() => {
            dragRef.current.active = false;
          }}
        >
          <div className="graph-toolbar">
            <button
              type="button"
              className="btn btn-sm"
              aria-label="Zoom in"
              onClick={() => setZoom((z) => Math.min(3.5, Number((z + 0.25).toFixed(2))))}
            >
              +
            </button>
            <button
              type="button"
              className="btn btn-sm"
              aria-label="Zoom out"
              onClick={() => setZoom((z) => Math.max(0.35, Number((z - 0.25).toFixed(2))))}
            >
              &minus;
            </button>
            <button type="button" className="btn btn-sm" onClick={fitToScreen}>
              Fit
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => void toggleFullscreen()}
            >
              {isFullscreen ? 'Exit Fullscreen' : 'Fullscreen'}
            </button>
          </div>

          <svg
            width="100%"
            height="100%"
            viewBox={`0 0 ${layout.width} ${layout.height}`}
            style={{ cursor: 'grab' }}
            role="img"
            aria-label="Interactive distributed 2D identity graph"
          >
            <g transform={`translate(${pan.x}, ${pan.y}) scale(${zoom})`}>
              {visibleEdges.map((edge) => {
                const p1 = layout.positions.get(edge.source);
                const p2 = layout.positions.get(edge.target);
                if (!p1 || !p2) return null;
                const isRelated = highlightSet.edgeIds.has(edge.id);
                const dimmed = highlightSet.active && !isRelated;
                const relColor = getRelationshipColor(edge.relationship);
                return (
                  <line
                    key={edge.id}
                    data-interactive="true"
                    x1={p1.x}
                    y1={p1.y}
                    x2={p2.x}
                    y2={p2.y}
                    stroke={isRelated ? relColor : '#334155'}
                    strokeOpacity={dimmed ? 0.12 : isRelated ? 0.95 : 0.42}
                    strokeWidth={isRelated ? 2.4 : 1.15}
                    style={{ cursor: 'pointer' }}
                    onClick={() => {
                      setSelectedEdgeId(edge.id);
                      setSelectedNodeId(null);
                    }}
                  />
                );
              })}

              {visibleNodes.map((node) => {
                const pos = layout.positions.get(node.id);
                if (!pos) return null;
                const isSelected = selectedNodeId === node.id;
                const isConnected = highlightSet.nodeIds.has(node.id);
                const dimmed = highlightSet.active && !isConnected;
                const color = ENTITY_COLORS[node.type];
                const displayLabel = formatEntityLabel(node.id, node.label, node.type);
                const shortLabel =
                  displayLabel.length > 22 ? `${displayLabel.slice(0, 20)}...` : displayLabel;

                return (
                  <g
                    key={node.id}
                    data-interactive="true"
                    tabIndex={0}
                    role="button"
                    aria-label={`${node.type} ${displayLabel}`}
                    transform={`translate(${pos.x}, ${pos.y})`}
                    style={{ cursor: 'pointer', opacity: dimmed ? 0.2 : 1 }}
                    onClick={() => {
                      setSelectedNodeId(node.id);
                      setSelectedEdgeId(null);
                    }}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        setSelectedNodeId(node.id);
                        setSelectedEdgeId(null);
                      }
                    }}
                  >
                    {isSelected && (
                      <circle
                        data-interactive="true"
                        r={15}
                        fill="none"
                        stroke={color}
                        strokeOpacity={0.45}
                        strokeWidth={2}
                      />
                    )}
                    <circle
                      data-interactive="true"
                      r={isSelected ? 10 : isConnected && highlightSet.active ? 8.5 : 7}
                      fill={color}
                      stroke={isSelected ? '#EEF2F7' : '#0C1015'}
                      strokeWidth={isSelected ? 2.5 : 1.5}
                    />
                    <text
                      data-interactive="true"
                      x={11}
                      y={4}
                      fill={isSelected || isConnected ? '#EEF2F7' : '#B0BCCB'}
                      fontSize="10.5"
                      fontWeight={isSelected ? 600 : 400}
                    >
                      {shortLabel}
                    </text>
                  </g>
                );
              })}
            </g>
          </svg>

          <div className="graph-legend">
            {ENTITY_ORDER.map((type) => (
              <span key={type} className="legend-item">
                <span className="legend-swatch" style={{ backgroundColor: ENTITY_COLORS[type] }} />
                <span style={{ textTransform: 'capitalize' }}>{type}</span>
              </span>
            ))}
            {relationships.map((rel) => (
              <span key={rel} className="legend-item">
                <span
                  style={{
                    width: '12px',
                    height: '2.5px',
                    borderRadius: '2px',
                    backgroundColor: getRelationshipColor(rel),
                  }}
                />
                <span className="mono" style={{ fontSize: '10.5px' }}>
                  {rel}
                </span>
              </span>
            ))}
          </div>
        </div>

        <aside className="panel" aria-label="Graph selection details">
          <div className="panel-header">
            <h3 className="panel-title">
              {selectedNode ? 'Node Details' : selectedEdge ? 'Relationship Details' : 'Inspector'}
            </h3>
          </div>

          {selectedNode ? (
            <div style={{ display: 'grid', gap: '12px' }}>
              <dl className="kv-list">
                <div className="kv-row">
                  <dt className="kv-key">Display Label</dt>
                  <dd className="kv-val">{formatEntityLabel(selectedNode.id, selectedNode.label, selectedNode.type)}</dd>
                </div>
                <div className="kv-row">
                  <dt className="kv-key">Full Identifier</dt>
                  <dd className="kv-val mono">{selectedNode.id}</dd>
                </div>
                <div className="kv-row">
                  <dt className="kv-key">Type</dt>
                  <dd className="kv-val">{selectedNode.type}</dd>
                </div>
                <div className="kv-row">
                  <dt className="kv-key">Degree (In / Out)</dt>
                  <dd className="kv-val mono">
                    {selectedNode.degree} ({selectedNode.in_degree} / {selectedNode.out_degree})
                  </dd>
                </div>
              </dl>

              <div>
                <div style={{ fontSize: '12px', fontWeight: 600, marginBottom: '6px' }}>
                  Connected Relationships ({connectedEdges.length})
                </div>
                <div style={{ maxHeight: '250px', overflowY: 'auto', display: 'grid', gap: '6px' }}>
                  {connectedEdges.map((edge) => {
                    const srcNode = nodeById.get(edge.source);
                    const tgtNode = nodeById.get(edge.target);
                    const srcLabel = formatEntityLabel(edge.source, srcNode?.label, srcNode?.type);
                    const tgtLabel = formatEntityLabel(edge.target, tgtNode?.label, tgtNode?.type);
                    return (
                      <button
                        key={edge.id}
                        type="button"
                        className="panel"
                        style={{ padding: '8px', textAlign: 'start', cursor: 'pointer' }}
                        onClick={() => {
                          setSelectedEdgeId(edge.id);
                          setSelectedNodeId(null);
                        }}
                      >
                        <div style={{ fontSize: '11px', color: getRelationshipColor(edge.relationship), fontWeight: 600 }}>
                          {edge.relationship}
                        </div>
                        <div style={{ fontSize: '12px', color: 'var(--text-secondary)', marginTop: '2px' }}>
                          {srcLabel} &rarr; {tgtLabel}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>
          ) : selectedEdge ? (
            <dl className="kv-list">
              <div className="kv-row">
                <dt className="kv-key">Relationship</dt>
                <dd className="kv-val">{selectedEdge.relationship}</dd>
              </div>
              <div className="kv-row">
                <dt className="kv-key">Source</dt>
                <dd className="kv-val mono">{selectedEdge.source}</dd>
              </div>
              <div className="kv-row">
                <dt className="kv-key">Target</dt>
                <dd className="kv-val mono">{selectedEdge.target}</dd>
              </div>
              <div className="kv-row">
                <dt className="kv-key">Evidence Table</dt>
                <dd className="kv-val mono">{selectedEdge.evidence}</dd>
              </div>
            </dl>
          ) : (
            <p style={{ margin: 0, fontSize: '13px', color: 'var(--text-muted)' }}>
              Click any node or edge in the network to highlight connected paths and inspect its full identifier,
              degree, and evidence source. Drag to pan and scroll to zoom.
            </p>
          )}
        </aside>
      </div>
    </div>
  );
}
