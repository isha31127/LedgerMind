import logging
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Any
from uuid import UUID

import psycopg
from fastapi import Depends
from psycopg import Connection

from app.core.db_helpers import (
    fetch_all_dicts,
    fetch_count,
    fetch_one_dict,
    map_psycopg_error,
)
from app.core.dependencies import get_current_user
from app.core.exceptions import ForbiddenOperationError, ResourceNotFoundError
from app.db.connection import get_db_connection
from app.modules.auth.schema import UserResponse

logger = logging.getLogger(__name__)


class RoleName(StrEnum):
    """Supported application RBAC roles matching the roles table."""

    USER = "USER"
    ADMIN = "ADMIN"


class PermissionCode(StrEnum):
    """Granular RBAC permission codes matching the permissions table."""

    ACCOUNT_CREATE = "account:create"
    ACCOUNT_READ = "account:read"
    ACCOUNT_UPDATE = "account:update"
    ACCOUNT_DELETE = "account:delete"
    TRANSACTION_CREATE = "transaction:create"
    TRANSACTION_READ = "transaction:read"
    TRANSACTION_UPDATE = "transaction:update"
    TRANSACTION_DELETE = "transaction:delete"
    BUDGET_CREATE = "budget:create"
    BUDGET_READ = "budget:read"
    BUDGET_UPDATE = "budget:update"
    BUDGET_DELETE = "budget:delete"
    GOAL_CREATE = "goal:create"
    GOAL_READ = "goal:read"
    GOAL_UPDATE = "goal:update"
    GOAL_DELETE = "goal:delete"
    CATEGORY_MANAGE = "category:manage"
    STATEMENT_UPLOAD = "statement:upload"
    STATEMENT_READ = "statement:read"
    STATEMENT_UPDATE = "statement:update"
    INVESTMENT_RESEARCH = "investment:research"
    ADVISOR_CHAT = "advisor:chat"
    ADVISOR_INSIGHT_READ = "advisor:insight:read"
    USER_READ = "user:read"
    USER_UPDATE = "user:update"
    USER_MANAGE = "user:manage"
    ROLE_MANAGE = "role:manage"
    LOGS_READ = "logs:read"
    RECURRING_CREATE = "recurring:create"
    RECURRING_READ = "recurring:read"
    RECURRING_UPDATE = "recurring:update"
    RECURRING_DELETE = "recurring:delete"


ROLE_PERMISSIONS: dict[RoleName, frozenset[PermissionCode]] = {
    RoleName.USER: frozenset(
        {
            PermissionCode.ACCOUNT_CREATE,
            PermissionCode.ACCOUNT_READ,
            PermissionCode.ACCOUNT_UPDATE,
            PermissionCode.ACCOUNT_DELETE,
            PermissionCode.TRANSACTION_CREATE,
            PermissionCode.TRANSACTION_READ,
            PermissionCode.TRANSACTION_UPDATE,
            PermissionCode.TRANSACTION_DELETE,
            PermissionCode.BUDGET_CREATE,
            PermissionCode.BUDGET_READ,
            PermissionCode.BUDGET_UPDATE,
            PermissionCode.BUDGET_DELETE,
            PermissionCode.GOAL_CREATE,
            PermissionCode.GOAL_READ,
            PermissionCode.GOAL_UPDATE,
            PermissionCode.GOAL_DELETE,
            PermissionCode.CATEGORY_MANAGE,
            PermissionCode.STATEMENT_UPLOAD,
            PermissionCode.STATEMENT_READ,
            PermissionCode.STATEMENT_UPDATE,
            PermissionCode.INVESTMENT_RESEARCH,
            PermissionCode.ADVISOR_CHAT,
            PermissionCode.ADVISOR_INSIGHT_READ,
            PermissionCode.USER_READ,
            PermissionCode.USER_UPDATE,
            PermissionCode.RECURRING_CREATE,
            PermissionCode.RECURRING_READ,
            PermissionCode.RECURRING_UPDATE,
            PermissionCode.RECURRING_DELETE,
        }
    ),
    RoleName.ADMIN: frozenset(
        {
            PermissionCode.USER_READ,
            PermissionCode.USER_UPDATE,
            PermissionCode.USER_MANAGE,
            PermissionCode.ROLE_MANAGE,
            PermissionCode.LOGS_READ,
        }
    ),
}


@dataclass(frozen=True)
class AuthorizationContext:
    """Trusted user identity paired with database-resolved roles and permissions."""

    user: UserResponse
    roles: frozenset[str]
    permissions: frozenset[str]

    def has_role(self, *allowed_roles: str | RoleName) -> bool:
        """Return True if the caller holds at least one of allowed_roles."""
        normalized = {str(role).upper() for role in allowed_roles}
        return bool(self.roles & normalized)

    def has_permissions(self, *required_permissions: str | PermissionCode) -> bool:
        """Return True if the caller holds every required permission."""
        required = {str(perm) for perm in required_permissions}
        return required.issubset(self.permissions)


class AuthorizationRepository:
    """Parameterized Psycopg SQL queries for RBAC roles and permissions."""

    def get_user_roles(self, conn: Connection, user_id: UUID) -> frozenset[str]:
        """Fetch all role names assigned to user_id in user_roles."""
        rows = fetch_all_dicts(
            conn,
            """
            SELECT r.name
            FROM roles AS r
            INNER JOIN user_roles AS ur ON ur.role_id = r.id
            WHERE ur.user_id = %s
            """,
            (user_id,),
        )
        return frozenset(str(row["name"]).upper() for row in rows if row.get("name"))

    def get_user_permissions(self, conn: Connection, user_id: UUID) -> frozenset[str]:
        """Fetch all permission names granted via role_permissions for user_id."""
        rows = fetch_all_dicts(
            conn,
            """
            SELECT DISTINCT p.name
            FROM permissions AS p
            INNER JOIN role_permissions AS rp ON rp.permission_id = p.id
            INNER JOIN user_roles AS ur ON ur.role_id = rp.role_id
            WHERE ur.user_id = %s
            """,
            (user_id,),
        )
        return frozenset(str(row["name"]) for row in rows if row.get("name"))

    def get_role_by_name(self, conn: Connection, role_name: str | RoleName) -> dict[str, Any] | None:
        """Look up a role definition by canonical uppercase name."""
        return fetch_one_dict(
            conn,
            """
            SELECT id, name, description, created_at
            FROM roles
            WHERE UPPER(name) = UPPER(%s)
            """,
            (str(role_name),),
        )

    def get_roles_and_permissions(
        self,
        conn: Connection,
        user_id: UUID,
    ) -> tuple[frozenset[str], frozenset[str]]:
        """Fetch roles and granted permissions for user_id in a single SQL query."""
        rows = fetch_all_dicts(
            conn,
            """
            SELECT DISTINCT
                r.name AS role_name,
                p.name AS permission_name
            FROM user_roles AS ur
            INNER JOIN roles AS r ON r.id = ur.role_id
            LEFT JOIN role_permissions AS rp ON rp.role_id = r.id
            LEFT JOIN permissions AS p ON p.id = rp.permission_id
            WHERE ur.user_id = %s
            """,
            (user_id,),
        )
        roles = frozenset(
            str(row["role_name"]).upper()
            for row in rows
            if row.get("role_name")
        )
        permissions = frozenset(
            str(row["permission_name"])
            for row in rows
            if row.get("permission_name")
        )
        return roles, permissions

    def user_exists(self, conn: Connection, user_id: UUID) -> bool:
        """Check whether a user row exists by primary key UUID."""
        row = fetch_one_dict(
            conn,
            "SELECT id FROM users WHERE id = %s",
            (user_id,),
        )
        return row is not None

    def assign_role(
        self,
        conn: Connection,
        user_id: UUID,
        role_name: str | RoleName,
    ) -> None:
        """Assign an existing role to user_id idempotently (no commit)."""
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO user_roles (user_id, role_id)
                SELECT %s, r.id
                FROM roles AS r
                WHERE UPPER(r.name) = UPPER(%s)
                ON CONFLICT (user_id, role_id) DO NOTHING
                """,
                (user_id, str(role_name)),
            )

    def revoke_role(
        self,
        conn: Connection,
        user_id: UUID,
        role_name: str | RoleName,
    ) -> bool:
        """Revoke an assigned role from user_id (no commit)."""
        with conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM user_roles AS ur
                USING roles AS r
                WHERE ur.role_id = r.id
                  AND ur.user_id = %s
                  AND UPPER(r.name) = UPPER(%s)
                """,
                (user_id, str(role_name)),
            )
            return cur.rowcount > 0

    def list_roles(self, conn: Connection) -> list[dict[str, Any]]:
        """List all defined RBAC roles."""
        return fetch_all_dicts(
            conn,
            """
            SELECT id, name, description, created_at
            FROM roles
            ORDER BY name ASC
            """,
        )

    def list_users_with_roles(
        self,
        conn: Connection,
        *,
        limit: int,
        offset: int,
    ) -> tuple[list[dict[str, Any]], int]:
        """Fetch paginated user metadata and assigned role names without secrets."""
        total = fetch_count(conn, "SELECT COUNT(*) AS total FROM users")
        rows = fetch_all_dicts(
            conn,
            """
            SELECT
                u.id,
                u.full_name,
                u.email,
                u.created_at,
                COALESCE(
                    ARRAY_AGG(r.name ORDER BY r.name)
                        FILTER (WHERE r.name IS NOT NULL),
                    ARRAY[]::VARCHAR[]
                ) AS roles
            FROM users AS u
            LEFT JOIN user_roles AS ur ON ur.user_id = u.id
            LEFT JOIN roles AS r ON r.id = ur.role_id
            GROUP BY u.id, u.full_name, u.email, u.created_at
            ORDER BY u.created_at DESC
            LIMIT %s OFFSET %s
            """,
            (limit, offset),
        )
        return rows, total


_default_authz_repo = AuthorizationRepository()


def get_authorization_context(
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
) -> AuthorizationContext:
    """Resolve authenticated user's roles and permissions from PostgreSQL."""
    try:
        roles, permissions = _default_authz_repo.get_roles_and_permissions(
            conn, current_user.id
        )
    except psycopg.Error as exc:
        raise map_psycopg_error(exc) from None

    return AuthorizationContext(
        user=current_user,
        roles=roles,
        permissions=permissions,
    )


def require_roles(*allowed_roles: str | RoleName) -> Callable[..., AuthorizationContext]:
    """Dependency factory enforcing that the authenticated user has an allowed role."""
    if not allowed_roles:
        raise ValueError("At least one role must be specified.")

    def _role_guard(
        authz: Annotated[AuthorizationContext, Depends(get_authorization_context)],
    ) -> AuthorizationContext:
        if not authz.has_role(*allowed_roles):
            logger.warning(
                "Authorization denied by role guard for user %s.",
                authz.user.id,
            )
            raise ForbiddenOperationError(
                "You do not have permission to perform this action."
            )
        return authz

    return _role_guard


def require_permissions(
    *required_permissions: str | PermissionCode,
) -> Callable[..., AuthorizationContext]:
    """Dependency factory enforcing that the caller holds all required permissions."""
    if not required_permissions:
        raise ValueError("At least one permission must be specified.")

    def _permission_guard(
        authz: Annotated[AuthorizationContext, Depends(get_authorization_context)],
    ) -> AuthorizationContext:
        if not authz.has_permissions(*required_permissions):
            logger.warning(
                "Authorization denied by permission guard for user %s.",
                authz.user.id,
            )
            raise ForbiddenOperationError(
                "You do not have permission to perform this action."
            )
        return authz

    return _permission_guard


def ensure_resource_owner(
    resource_user_id: UUID | None,
    current_user: UserResponse,
    *,
    raise_forbidden: bool = False,
    detail: str | None = None,
) -> None:
    """Validate that a fetched resource belongs to the authenticated user."""
    if resource_user_id is None or resource_user_id != current_user.id:
        if raise_forbidden:
            raise ForbiddenOperationError(
                detail or "You do not have permission to access this resource."
            )
        raise ResourceNotFoundError(detail or "Resource not found.")


__all__ = [
    "ROLE_PERMISSIONS",
    "AuthorizationContext",
    "AuthorizationRepository",
    "PermissionCode",
    "RoleName",
    "ensure_resource_owner",
    "get_authorization_context",
    "require_permissions",
    "require_roles",
]
