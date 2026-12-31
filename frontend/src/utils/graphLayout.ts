import type { EntityType, GraphEdge, GraphNode } from '../types/api';

export interface Point2D {
  x: number;
  y: number;
}

export interface GraphLayoutResult {
  positions: Map<string, Point2D>;
  width: number;
  height: number;
}

const TYPE_SECTOR_ANGLE: Record<EntityType, number> = {
  human: -Math.PI * 0.75,
  machine: -Math.PI * 0.25,
  group: Math.PI * 0.25,
  role: Math.PI * 0.75,
  client: 0,
};

export function computeDistributedGraphLayout(
  nodes: GraphNode[],
  edges: GraphEdge[],
): GraphLayoutResult {
  const positions = new Map<string, Point2D>();
  if (nodes.length === 0) {
    return { positions, width: 1000, height: 640 };
  }

  const n = nodes.length;
  const width = 1120;
  const height = 720;
  const cx = width / 2;
  const cy = height / 2;

  if (n === 1) {
    positions.set(nodes[0].id, { x: cx, y: cy });
    return { positions, width, height };
  }

  // Deterministic initial placement distributed by entity type sector + spiral offset
  const typeCounters: Record<EntityType, number> = {
    human: 0,
    machine: 0,
    group: 0,
    role: 0,
    client: 0,
  };

  const idxById = new Map<string, number>();
  const xs = new Float64Array(n);
  const ys = new Float64Array(n);
  const dxs = new Float64Array(n);
  const dys = new Float64Array(n);

  nodes.forEach((node, i) => {
    idxById.set(node.id, i);
    const localIdx = typeCounters[node.type];
    typeCounters[node.type] += 1;

    const baseAngle = TYPE_SECTOR_ANGLE[node.type] ?? 0;
    const spreadAngle = baseAngle + (localIdx % 7) * 0.22 - 0.66;
    const ring = 110 + Math.floor(localIdx / 7) * 68 + (i % 3) * 18;

    xs[i] = cx + Math.cos(spreadAngle) * ring;
    ys[i] = cy + Math.sin(spreadAngle) * ring;
  });

  const edgePairs: Array<[number, number]> = [];
  for (const e of edges) {
    const s = idxById.get(e.source);
    const t = idxById.get(e.target);
    if (s !== undefined && t !== undefined && s !== t) {
      edgePairs.push([s, t]);
    }
  }

  const iterations = n > 240 ? 45 : n > 120 ? 75 : 110;
  const idealDist = Math.max(68, Math.min(125, Math.sqrt((width * height) / Math.max(2, n)) * 0.72));
  const repulsionStrength = idealDist * idealDist * 0.75;
  const maxStepBase = 48;

  for (let iter = 0; iter < iterations; iter += 1) {
    dxs.fill(0);
    dys.fill(0);

    // Pairwise repulsion
    for (let i = 0; i < n; i += 1) {
      for (let j = i + 1; j < n; j += 1) {
        let dx = xs[i] - xs[j];
        let dy = ys[i] - ys[j];
        let distSq = dx * dx + dy * dy;
        if (distSq < 1) {
          dx = ((i % 5) - 2) * 0.7 + 0.3;
          dy = ((j % 5) - 2) * 0.7 - 0.3;
          distSq = dx * dx + dy * dy;
        }
        if (distSq > 160000) continue; // skip far pairs for speed
        const dist = Math.sqrt(distSq);
        const force = repulsionStrength / distSq;
        const fx = (dx / dist) * force;
        const fy = (dy / dist) * force;
        dxs[i] += fx;
        dys[i] += fy;
        dxs[j] -= fx;
        dys[j] -= fy;
      }
    }

    // Edge attraction
    for (let eIdx = 0; eIdx < edgePairs.length; eIdx += 1) {
      const [s, t] = edgePairs[eIdx];
      const dx = xs[t] - xs[s];
      const dy = ys[t] - ys[s];
      const dist = Math.max(1, Math.sqrt(dx * dx + dy * dy));
      const force = ((dist - idealDist) * 0.12);
      const fx = (dx / dist) * force;
      const fy = (dy / dist) * force;
      dxs[s] += fx;
      dys[s] += fy;
      dxs[t] -= fx;
      dys[t] -= fy;
    }

    // Gentle center gravity
    for (let i = 0; i < n; i += 1) {
      dxs[i] += (cx - xs[i]) * 0.025;
      dys[i] += (cy - ys[i]) * 0.025;
    }

    const temp = maxStepBase * (1 - iter / (iterations + 4));
    for (let i = 0; i < n; i += 1) {
      const disp = Math.sqrt(dxs[i] * dxs[i] + dys[i] * dys[i]);
      if (disp > 0) {
        const step = Math.min(disp, temp);
        xs[i] += (dxs[i] / disp) * step;
        ys[i] += (dys[i] / disp) * step;
      }
    }
  }

  // Normalize into padded canvas bounds
  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  for (let i = 0; i < n; i += 1) {
    if (xs[i] < minX) minX = xs[i];
    if (xs[i] > maxX) maxX = xs[i];
    if (ys[i] < minY) minY = ys[i];
    if (ys[i] > maxY) maxY = ys[i];
  }

  const pad = 70;
  const spanX = Math.max(1, maxX - minX);
  const spanY = Math.max(1, maxY - minY);
  const targetW = width - pad * 2;
  const targetH = height - pad * 2;

  for (let i = 0; i < n; i += 1) {
    const nx = pad + ((xs[i] - minX) / spanX) * targetW;
    const ny = pad + ((ys[i] - minY) / spanY) * targetH;
    positions.set(nodes[i].id, { x: nx, y: ny });
  }

  return { positions, width, height };
}
