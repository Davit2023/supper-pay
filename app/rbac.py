"""Role-based access control for admin console."""

from __future__ import annotations

from typing import TYPE_CHECKING, FrozenSet

if TYPE_CHECKING:
    from app.models import AdminUser

ROLE_SUPERADMIN = "superadmin"
ROLE_ADMIN = "admin"
ROLE_OPERATOR = "operator"
ROLE_VIEWER = "viewer"

VALID_ROLES: FrozenSet[str] = frozenset(
    {ROLE_SUPERADMIN, ROLE_ADMIN, ROLE_OPERATOR, ROLE_VIEWER}
)

PERM_VIEW_DASHBOARD = "view_dashboard"
PERM_VIEW_PAYMENTS = "view_payments"
PERM_REFRESH_PAYMENTS = "refresh_payments"
PERM_MANAGE_API_KEYS = "manage_api_keys"
PERM_MANAGE_SECURITY = "manage_security"
PERM_VIEW_LOGS = "view_logs"
PERM_MANAGE_USERS = "manage_users"

_ROLE_PERMISSIONS: dict[str, FrozenSet[str]] = {
    ROLE_SUPERADMIN: frozenset(
        {
            PERM_VIEW_DASHBOARD,
            PERM_VIEW_PAYMENTS,
            PERM_REFRESH_PAYMENTS,
            PERM_MANAGE_API_KEYS,
            PERM_MANAGE_SECURITY,
            PERM_VIEW_LOGS,
            PERM_MANAGE_USERS,
        }
    ),
    ROLE_ADMIN: frozenset(
        {
            PERM_VIEW_DASHBOARD,
            PERM_VIEW_PAYMENTS,
            PERM_REFRESH_PAYMENTS,
            PERM_MANAGE_API_KEYS,
            PERM_MANAGE_SECURITY,
            PERM_VIEW_LOGS,
            PERM_MANAGE_USERS,
        }
    ),
    ROLE_OPERATOR: frozenset(
        {
            PERM_VIEW_DASHBOARD,
            PERM_VIEW_PAYMENTS,
            PERM_REFRESH_PAYMENTS,
            PERM_MANAGE_API_KEYS,
            PERM_VIEW_LOGS,
        }
    ),
    ROLE_VIEWER: frozenset(
        {
            PERM_VIEW_DASHBOARD,
            PERM_VIEW_PAYMENTS,
            PERM_VIEW_LOGS,
        }
    ),
}


def normalize_role(role: str | None) -> str:
    r = (role or ROLE_VIEWER).strip().lower()
    return r if r in VALID_ROLES else ROLE_VIEWER


def permissions_for_role(role: str | None) -> FrozenSet[str]:
    return _ROLE_PERMISSIONS.get(normalize_role(role), _ROLE_PERMISSIONS[ROLE_VIEWER])


def has_permission(user: AdminUser | None, permission: str) -> bool:
    if user is None or not user.is_active:
        return False
    return permission in permissions_for_role(getattr(user, "role", None))


def assignable_roles(actor_role: str) -> list[str]:
    ar = normalize_role(actor_role)
    if ar == ROLE_SUPERADMIN:
        return [ROLE_SUPERADMIN, ROLE_ADMIN, ROLE_OPERATOR, ROLE_VIEWER]
    if ar == ROLE_ADMIN:
        return [ROLE_ADMIN, ROLE_OPERATOR, ROLE_VIEWER]
    return []


def can_assign_role(actor: AdminUser | None, new_role: str) -> bool:
    if actor is None:
        return False
    return normalize_role(new_role) in assignable_roles(actor.role)


def can_manage_target(actor: AdminUser | None, target: AdminUser | None) -> bool:
    if actor is None or target is None or not has_permission(actor, PERM_MANAGE_USERS):
        return False
    if actor.id == target.id:
        return True
    if normalize_role(target.role) == ROLE_SUPERADMIN:
        return normalize_role(actor.role) == ROLE_SUPERADMIN
    if normalize_role(actor.role) == ROLE_ADMIN:
        return True
    return normalize_role(actor.role) == ROLE_SUPERADMIN
