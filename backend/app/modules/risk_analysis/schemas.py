"""Public assessment contract. Only expose selected snapshot evidence."""
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from .policy import Rule, Severity


class RoleEvidence(BaseModel):
    role_id: str
    scope: Literal["realm", "client"]
    client_id: str | None
    client: str | None
    name: str
    direct: bool
    inherited: bool
    privilege_status: Literal["approved", "unapproved", "unclassified"]


class Evidence(BaseModel):
    enabled: bool
    service_client_id: str | None
    roles: list[RoleEvidence]
    count: int
    limit: int | None = None


class Finding(BaseModel):
    finding_id: UUID
    rule_id: Rule
    identity_id: str
    identity_type: Literal["human", "machine"]
    severity: Severity
    explanation: str
    evidence: Evidence
    recommended_action: str
    organization_id: UUID
    snapshot_id: UUID
    policy_version: str


class Assessment(BaseModel):
    organization_id: UUID
    snapshot_id: UUID
    policy_version: str
    evaluated_rules: list[Rule]
    severity_counts: dict[Severity, int]
    findings: list[Finding]
