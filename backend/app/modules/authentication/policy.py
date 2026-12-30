"""Closed set of application roles and grants. No implied administrator wildcard."""
from enum import StrEnum


class Role(StrEnum):
    PLATFORM_ADMIN = "platform-admin"
    ORGANIZATION_ADMIN = "organization-admin"
    SECURITY_ANALYST = "security-analyst"
    AUDITOR = "auditor"


class Permission(StrEnum):
    MANAGE_ORGANIZATIONS = "organizations.manage"
    VIEW_IDENTITIES = "identities.view"
    VIEW_RISKS = "risks.view"
    VIEW_AUDIT = "audit.view"
    RUN_SIMULATIONS = "simulations.run"
    RECOMMEND = "remediation.recommend"
    MANAGE_RESOURCES = "resources.manage"
    INVESTIGATE = "risks.investigate"
    APPROVE = "remediation.approve"


READ = frozenset({Permission.VIEW_IDENTITIES, Permission.VIEW_RISKS, Permission.VIEW_AUDIT})
ANALYZE = READ | {Permission.INVESTIGATE, Permission.RUN_SIMULATIONS, Permission.RECOMMEND}
GRANTS = {
    Role.AUDITOR: READ,
    Role.SECURITY_ANALYST: ANALYZE,
    Role.ORGANIZATION_ADMIN: ANALYZE | {
        Permission.MANAGE_RESOURCES, Permission.APPROVE,
    },
    Role.PLATFORM_ADMIN: frozenset({Permission.MANAGE_ORGANIZATIONS}),
}


def application_roles(claims: dict) -> frozenset[Role]:
    """Called only after JWT verification. Reject the whole set on malformed input."""
    resources = claims.get("resource_access")
    if claims.get("azp") != "accesstwin-frontend" or not isinstance(resources, dict):
        return frozenset()
    client = resources.get("accesstwin-api")
    roles = client.get("roles") if isinstance(client, dict) else None
    if not isinstance(roles, list) or not all(isinstance(r, str) for r in roles):
        return frozenset()
    try:
        return frozenset(Role(r) for r in roles)
    except ValueError:
        return frozenset()
