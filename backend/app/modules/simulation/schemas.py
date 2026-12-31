"""Graph keys are qualified exactly as in the snapshot API."""
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.risk_analysis.schemas import Finding

Identity = Annotated[str, Field(pattern=r"^(human|machine):[A-Za-z0-9_:-]{1,255}$")]
Role = Annotated[str, Field(pattern=r"^role:[A-Za-z0-9_:-]{1,255}$")]
Key = Annotated[str, Field(pattern=r"^(human|machine|group|role):[A-Za-z0-9_:-]{1,255}$")]


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    source: Key
    target: Key
    relationship: Literal["direct_role", "member_of", "group_role"]

    @property
    def edge(self):
        return self.source, self.target, self.relationship


class Requirements(BaseModel):
    model_config = ConfigDict(extra="forbid")
    required: dict[Identity, Annotated[list[Role], Field(max_length=64)]] = Field(
        default_factory=dict, max_length=64)


class SimulationRequest(Requirements):
    changes: list[Change] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def unique_changes(self):
        if len(set(self.changes)) != len(self.changes):
            raise ValueError("Repeated removal")
        return self


class RecommendationRequest(Requirements):
    identity_id: Identity


class Impact(BaseModel):
    identity_id: str
    removed: list[str]
    preserved: list[str]
    required_lost: list[str] | None


class Outcome(BaseModel):
    changes: list[Change]
    affected: list[Impact]
    safety: Literal["unknown", "required_access_lost", "declared_access_preserved"]
    resolved: list[Finding]
    introduced: list[Finding]
    remaining_count: int


class Scope(BaseModel):
    organization_id: UUID
    snapshot_id: UUID
    policy_version: str
    before_count: int


class Simulation(Scope):
    result: Outcome


class Recommendations(Scope):
    identity_id: str
    evaluated: int
    eligible_edges: int
    search_truncated: bool
    rejected_required: int
    rejected_unknown: int
    safety_unknown: bool
    recommendations: list[Outcome]
