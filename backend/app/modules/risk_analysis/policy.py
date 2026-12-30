"""Server-owned, versioned review policy. No request-controlled exceptions."""
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Rule(StrEnum):
    PRIVILEGED = "R001"
    MACHINE = "R002"
    DISABLED = "R003"
    CONFLICT = "R004"
    VOLUME = "R005"


class Severity(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Setting(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)


class RoleRef(Setting):
    # Null client means a realm role in the snapshot's organization.
    client: str | None = Field(default=None, min_length=1, max_length=255)
    name: str = Field(min_length=1, max_length=255)


class Approval(Setting):
    organization_id: UUID
    identity_id: str = Field(pattern=r"^(human|machine):[a-zA-Z0-9_:-]{1,255}$")
    role: RoleRef


ADMIN = RoleRef(client="accesstwin-api", name="organization-admin")
AUDITOR = RoleRef(client="accesstwin-api", name="auditor")
MANAGEMENT = frozenset(
    RoleRef(client="realm-management", name=name)
    for name in ("realm-admin", "manage-users", "manage-clients", "manage-realm", "impersonation")
)


class Policy(Setting):
    version: str = Field(default="014.1", min_length=1, max_length=64)
    enabled: frozenset[Rule] = frozenset(Rule)
    privileged: frozenset[RoleRef] = MANAGEMENT | {ADMIN}
    approvals: frozenset[Approval] = frozenset()
    conflicts: tuple[tuple[RoleRef, RoleRef], ...] = ((ADMIN, AUDITOR),)
    volume_exclusions: frozenset[RoleRef] = frozenset()
    max_unapproved_privileged: int = Field(default=1, ge=0)
    max_effective_roles: int = Field(default=15, ge=0)
    severities: tuple[tuple[Rule, Severity], ...] = (
        (Rule.PRIVILEGED, Severity.HIGH),
        (Rule.MACHINE, Severity.HIGH),
        (Rule.DISABLED, Severity.MEDIUM),
        (Rule.CONFLICT, Severity.HIGH),
        (Rule.VOLUME, Severity.MEDIUM),
    )

    @model_validator(mode="after")
    def validate_rules(self):
        pairs = {frozenset(pair) for pair in self.conflicts}
        if len(pairs) != len(self.conflicts) or any(len(pair) != 2 for pair in pairs):
            raise ValueError("Conflicts must contain distinct, unique role pairs")
        if len(self.severities) != len(Rule) or set(dict(self.severities)) != set(Rule):
            raise ValueError("Provide one severity for each rule")
        if any(item.role not in self.privileged for item in self.approvals):
            raise ValueError("Approvals must reference configured privileged roles")
        return self


DEFAULT_POLICY = Policy()
