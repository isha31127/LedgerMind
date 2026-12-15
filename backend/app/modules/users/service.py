from uuid import UUID

import psycopg
from psycopg import Connection

from app.core.authorization import AuthorizationRepository, RoleName
from app.core.db_helpers import map_psycopg_error
from app.core.exceptions import AppError, ResourceNotFoundError
from app.modules.audit.schema import AuditActorType
from app.modules.audit.service import AuditService
from app.modules.users.schema import (
    AdminUserSummaryResponse,
    RoleAssignmentResponse,
    RoleResponse,
)
from app.schemas.pagination import PaginatedResponse, PaginationParams


class UserAdminService:
    """Service layer for RBAC role inspection and administrative role management."""

    def __init__(
        self,
        authz_repo: AuthorizationRepository | None = None,
        audit_service: AuditService | None = None,
    ) -> None:
        self._authz_repo = authz_repo or AuthorizationRepository()
        self._audit = audit_service or AuditService()

    def list_roles(self, conn: Connection) -> list[RoleResponse]:
        """Return all configured RBAC roles."""
        try:
            rows = self._authz_repo.list_roles(conn)
        except psycopg.Error as exc:
            raise map_psycopg_error(exc) from None
        return [RoleResponse.model_validate(row) for row in rows]

    def list_users(
        self,
        conn: Connection,
        pagination: PaginationParams,
    ) -> PaginatedResponse[AdminUserSummaryResponse]:
        """List paginated user summaries and role assignments without credentials."""
        try:
            rows, total = self._authz_repo.list_users_with_roles(
                conn,
                limit=pagination.limit,
                offset=pagination.offset,
            )
        except psycopg.Error as exc:
            raise map_psycopg_error(exc) from None
        items = [AdminUserSummaryResponse.model_validate(row) for row in rows]
        return PaginatedResponse.create(
            items=items,
            total=total,
            page=pagination.page,
            page_size=pagination.page_size,
        )

    def assign_user_role(
        self,
        conn: Connection,
        user_id: UUID,
        role_name: RoleName,
        *,
        actor_user_id: UUID | None = None,
    ) -> RoleAssignmentResponse:
        """Assign an RBAC role to an existing user inside a DB transaction."""
        try:
            if not self._authz_repo.user_exists(conn, user_id):
                raise ResourceNotFoundError("User not found.")
            role = self._authz_repo.get_role_by_name(conn, role_name)
            if role is None:
                raise ResourceNotFoundError("Role not found.")
            self._authz_repo.assign_role(conn, user_id, role_name)
            self._audit.record_audit_log(
                conn,
                actor_user_id=actor_user_id,
                actor_type=AuditActorType.ADMIN,
                action="ROLE_ASSIGNED",
                resource_type="USER_ROLE",
                resource_id=user_id,
                metadata={"role": role_name.value},
            )
            conn.commit()
            roles = sorted(self._authz_repo.get_user_roles(conn, user_id))
        except AppError:
            conn.rollback()
            raise
        except psycopg.Error as exc:
            conn.rollback()
            raise map_psycopg_error(exc) from None

        return RoleAssignmentResponse(
            user_id=user_id,
            roles=roles,
            message=f"Role '{role_name.value}' assigned successfully.",
        )

    def revoke_user_role(
        self,
        conn: Connection,
        user_id: UUID,
        role_name: RoleName,
        *,
        actor_user_id: UUID | None = None,
    ) -> RoleAssignmentResponse:
        """Revoke an RBAC role from an existing user inside a DB transaction."""
        try:
            if not self._authz_repo.user_exists(conn, user_id):
                raise ResourceNotFoundError("User not found.")
            removed = self._authz_repo.revoke_role(conn, user_id, role_name)
            if not removed:
                raise ResourceNotFoundError("Role assignment not found.")
            self._audit.record_audit_log(
                conn,
                actor_user_id=actor_user_id,
                actor_type=AuditActorType.ADMIN,
                action="ROLE_REVOKED",
                resource_type="USER_ROLE",
                resource_id=user_id,
                metadata={"role": role_name.value},
            )
            conn.commit()
            roles = sorted(self._authz_repo.get_user_roles(conn, user_id))
        except AppError:
            conn.rollback()
            raise
        except psycopg.Error as exc:
            conn.rollback()
            raise map_psycopg_error(exc) from None

        return RoleAssignmentResponse(
            user_id=user_id,
            roles=roles,
            message=f"Role '{role_name.value}' revoked successfully.",
        )
