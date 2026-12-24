"""Configurable Role-Based Access Control (RBAC) matrix for franchise tenants (Phase 8)."""

from enum import Enum


class FranchiseRole(str, Enum):
    OWNER = "OWNER"
    DIRECTOR_OF_CRICKET = "DIRECTOR_OF_CRICKET"
    ANALYST = "ANALYST"
    SCOUT = "SCOUT"
    COACH = "COACH"


# Fine-grained permission registry matching Phase 8 Section 3
ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    FranchiseRole.OWNER.value: frozenset(
        {
            "analytics:read",
            "shortlist:read",
            "shortlist:write",
            "strategy:approve",
            "budget:read",
            "budget:write",
            "valuation:read",
            "notes:read",
            "notes:read_financial",
            "notes:write",
            "files:read",
            "files:read_financial",
            "files:write",
            "files:delete",
            "export:financial",
            "export:analytics",
            "audit:read",
            "members:manage",
        }
    ),
    FranchiseRole.DIRECTOR_OF_CRICKET.value: frozenset(
        {
            "analytics:read",
            "shortlist:read",
            "shortlist:write",
            "strategy:approve",
            "budget:read",
            "budget:write",
            "valuation:read",
            "notes:read",
            "notes:read_financial",
            "notes:write",
            "files:read",
            "files:read_financial",
            "files:write",
            "export:financial",
            "export:analytics",
            "audit:read",
        }
    ),
    FranchiseRole.ANALYST.value: frozenset(
        {
            "analytics:read",
            "shortlist:read",
            "budget:read_restricted",
            "valuation:read",
            "notes:read",
            "notes:write",
            "files:read",
            "export:analytics",
        }
    ),
    FranchiseRole.SCOUT.value: frozenset(
        {
            "analytics:read",
            "shortlist:read_limited",
            "notes:read",
            "notes:write",
            "files:read",
        }
    ),
    FranchiseRole.COACH.value: frozenset(
        {
            "analytics:read",
            "notes:read",
            "notes:write",
        }
    ),
}


def has_permission(role: str | None, permission: str) -> bool:
    if not role:
        return False
    perms = ROLE_PERMISSIONS.get(role.upper(), frozenset())
    if permission in perms:
        return True
    # Allow `shortlist:read_limited` to satisfy basic read checks where caller filters fields
    if permission == "shortlist:read" and "shortlist:read_limited" in perms:
        return True
    if permission == "budget:read" and "budget:read_restricted" in perms:
        return False  # Explicit strict check: restricted budget != full budget access
    return False


def can_view_financial_data(role: str | None) -> bool:
    return has_permission(role, "budget:read") or has_permission(role, "valuation:read")
