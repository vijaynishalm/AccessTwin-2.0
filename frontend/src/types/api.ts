export type Permission =
  | 'organizations.manage'
  | 'identities.view'
  | 'risks.view'
  | 'audit.view'
  | 'simulations.run'
  | 'remediation.recommend'
  | 'resources.manage'
  | 'risks.investigate'
  | 'remediation.approve';

export interface IdentityMe {
  iss: string;
  sub: string;
}

export interface AccessPermissions {
  organization_id: string | null;
  permissions: Permission[];
}

export interface ApiStatus {
  service: string;
  api_version: string;
  status: string;
}

export interface SnapshotItem {
  organization_id: string;
  snapshot_id: string;
  published_at: string;
  humans: number;
  services: number;
  groups: number;
  clients: number;
  roles: number;
}

export interface SnapshotPage {
  items: SnapshotItem[];
  has_more: boolean;
}

export interface IdentityItem {
  organization_id: string;
  snapshot_id: string;
  id: string;
  enabled: boolean;
  service_client_id: string | null;
  display_label: string | null;
}

export interface ClientItem {
  organization_id: string;
  snapshot_id: string;
  id: string;
  name: string;
}

export interface GroupItem {
  organization_id: string;
  snapshot_id: string;
  id: string;
  name: string;
  parent_id: string | null;
}

export interface RoleItem {
  organization_id: string;
  snapshot_id: string;
  id: string;
  name: string;
  client_id: string | null;
}

export interface InventoryPage<T> {
  snapshot_id: string | null;
  items: T[];
  has_more: boolean;
}

export type EntityType = 'human' | 'machine' | 'group' | 'role' | 'client';

export interface GraphNode {
  id: string;
  type: EntityType;
  label: string;
  degree: number;
  in_degree: number;
  out_degree: number;
  enabled?: boolean;
  service_client_id?: string | null;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  relationship: string;
  evidence: string;
}

export interface GraphResponse {
  snapshot: {
    organization_id: string;
    snapshot_id: string;
    published_at: string;
  };
  nodes: GraphNode[];
  edges: GraphEdge[];
  metrics: {
    total_nodes: number;
    total_edges: number;
    nodes_by_type: Record<EntityType, number>;
    edges_by_relationship: Record<string, number>;
    weakly_connected_components: number;
  };
}

export type RuleId = 'R001' | 'R002' | 'R003' | 'R004' | 'R005';
export type Severity = 'high' | 'medium' | 'low';

export interface RoleEvidence {
  role_id: string;
  scope: 'realm' | 'client';
  client_id: string | null;
  client: string | null;
  name: string;
  direct: boolean;
  inherited: boolean;
  privilege_status: 'approved' | 'unapproved' | 'unclassified';
}

export interface Evidence {
  enabled: boolean;
  service_client_id: string | null;
  roles: RoleEvidence[];
  count: number;
  limit: number | null;
}

export interface Finding {
  finding_id: string;
  rule_id: RuleId;
  identity_id: string;
  identity_type: 'human' | 'machine';
  severity: Severity;
  explanation: string;
  evidence: Evidence;
  recommended_action: string;
  organization_id: string;
  snapshot_id: string;
  policy_version: string;
}

export interface Assessment {
  organization_id: string;
  snapshot_id: string;
  policy_version: string;
  evaluated_rules: RuleId[];
  severity_counts: Record<Severity, number>;
  findings: Finding[];
}

export interface HybridSignal {
  score: number;
  threshold: number;
  flagged: boolean;
}

export interface HybridIdentity {
  identity_id: string;
  features: Record<string, number>;
  same_kind_peers: number;
  outside_normal_range: string[];
  isolation_forest: HybridSignal | null;
  lof: HybridSignal | null;
  agreement: 'both_flagged' | 'neither_flagged' | 'split' | null;
  advisory_review: boolean | null;
}

export interface HybridResponse {
  rules: Assessment;
  model_version: string;
  model_status: 'disabled' | 'initialization_failed' | 'available' | 'inference_failed';
  experimental: boolean;
  identity_count: number;
  insufficient_data: boolean;
  outside_synthetic_size_range: boolean;
  identities: HybridIdentity[];
}

export type RemovableRelationship = 'direct_role' | 'member_of' | 'group_role';

export interface Change {
  source: string;
  target: string;
  relationship: RemovableRelationship;
}

export interface SimulationRequest {
  changes: Change[];
  required: Record<string, string[]>;
}

export interface Impact {
  identity_id: string;
  removed: string[];
  preserved: string[];
  required_lost: string[] | null;
}

export interface Outcome {
  changes: Change[];
  affected: Impact[];
  safety: 'unknown' | 'required_access_lost' | 'declared_access_preserved';
  resolved: Finding[];
  introduced: Finding[];
  remaining_count: number;
}

export interface SimulationResponse {
  organization_id: string;
  snapshot_id: string;
  policy_version: string;
  before_count: number;
  result: Outcome;
}

export interface RecommendationRequest {
  identity_id: string;
  required: Record<string, string[]>;
}

export interface RecommendationsResponse {
  organization_id: string;
  snapshot_id: string;
  policy_version: string;
  before_count: number;
  identity_id: string;
  evaluated: number;
  eligible_edges: number;
  search_truncated: boolean;
  rejected_required: number;
  rejected_unknown: number;
  safety_unknown: boolean;
  recommendations: Outcome[];
}
