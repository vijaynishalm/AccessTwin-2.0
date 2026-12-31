import type { EntityType, GraphNode } from '../types/api';

const UUID_REGEX = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function isUuidLike(value: string | null | undefined): boolean {
  if (!value) return false;
  return UUID_REGEX.test(value.trim());
}

function shortStableCode(id: string): string {
  let hash = 2166136261;
  for (let i = 0; i < id.length; i += 1) {
    hash ^= id.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  return (hash >>> 0).toString(16).toUpperCase().padStart(6, '0').slice(0, 6);
}

const KIND_PREFIX: Record<string, string> = {
  human: 'Human',
  machine: 'Service',
  group: 'Group',
  role: 'Role',
  client: 'Client',
};

export function stablePseudonym(id: string, kind?: string): string {
  const prefix = (kind && KIND_PREFIX[kind]) || 'Identity';
  return `${prefix} · ${shortStableCode(id)}`;
}

export function formatEntityLabel(
  id: string,
  approvedLabel?: string | null,
  kind?: string,
): string {
  const trimmed = approvedLabel?.trim();
  if (trimmed && !isUuidLike(trimmed)) {
    return trimmed;
  }
  if (!isUuidLike(id) && id.length <= 32) {
    return id;
  }
  return stablePseudonym(id, kind);
}

export interface NodeLabelInfo {
  label: string;
  type: EntityType;
}

export function buildGraphLabelMap(nodes: GraphNode[]): Map<string, NodeLabelInfo> {
  const map = new Map<string, NodeLabelInfo>();
  for (const node of nodes) {
    map.set(node.id, {
      label: formatEntityLabel(node.id, node.label, node.type),
      type: node.type,
    });
  }
  return map;
}
