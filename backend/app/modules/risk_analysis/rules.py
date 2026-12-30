"""Evaluate only effective assignment evidence recorded by synchronization."""
from dataclasses import dataclass

from .policy import Policy, RoleRef, Rule
from .schemas import RoleEvidence


@dataclass(frozen=True)
class Match:
    rule: Rule
    roles: tuple[RoleEvidence, ...]
    explanation: str
    action: str
    limit: int | None = None


def evaluate(policy: Policy, kind: str, enabled: bool, grants: dict[RoleRef, RoleEvidence]):
    """Grants arrive in stable role-ID order, once per effective role."""
    privileged = tuple(g for g in grants.values() if g.privilege_status != "unclassified")
    unexpected = tuple(g for g in privileged if g.privilege_status == "unapproved")
    if not enabled:
        if Rule.DISABLED in policy.enabled and privileged:
            yield Match(
                Rule.DISABLED, privileged,
                f"Disabled identity retains {len(privileged)} privileged role(s). "
                "This is latent access for review, not evidence of active use.",
                "Confirm retention requirements and review the grants before re-enabling.",
            )
        return

    limit = policy.max_unapproved_privileged
    if Rule.PRIVILEGED in policy.enabled and len(unexpected) > limit:
        yield Match(
            Rule.PRIVILEGED, unexpected,
            f"{len(unexpected)} privileged roles lack a policy approval, exceeding the limit of {limit}.",
            "Check each listed privilege against the identity's required responsibilities.",
            limit,
        )
    if Rule.MACHINE in policy.enabled and kind == "machine" and unexpected:
        yield Match(
            Rule.MACHINE, unexpected,
            f"Service account has {len(unexpected)} administrative role(s) without a policy approval.",
            "Ask the service owner to verify the need for each administrative grant.",
        )
    if Rule.CONFLICT in policy.enabled:
        for left, right in policy.conflicts:
            if left in grants and right in grants:
                pair = tuple(sorted((grants[left], grants[right]), key=lambda g: g.role_id))
                yield Match(
                    Rule.CONFLICT, pair,
                    "Both roles in an explicit separation-of-duties conflict are assigned.",
                    "Review the two duties with their owners and confirm independent oversight.",
                )
    if Rule.VOLUME in policy.enabled:
        counted = tuple(g for ref, g in grants.items() if ref not in policy.volume_exclusions)
        limit = policy.max_effective_roles
        if len(counted) > limit:
            yield Match(
                Rule.VOLUME, counted,
                f"{len(counted)} distinct effective roles after exclusions exceed the limit of {limit}.",
                "Compare the listed grants with documented business and service requirements.",
                limit,
            )
