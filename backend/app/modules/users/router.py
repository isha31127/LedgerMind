from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from psycopg import Connection

from app.core.authorization import (
    AuthorizationContext,
    PermissionCode,
    RoleName,
    require_permissions,
    require_roles,
)
from app.db.connection import get_db_connection
from app.modules.users.schema import (
    AdminUserSummaryResponse,
    CurrentUserProfileResponse,
    RoleAssignmentRequest,
    RoleAssignmentResponse,
    RoleResponse,
)
from app.modules.users.service import UserAdminService
from app.schemas.pagination import PaginatedResponse, PaginationParams

users_router = APIRouter(prefix="/users", tags=["Users"])
admin_router = APIRouter(prefix="/admin", tags=["Admin RBAC"])


def get_user_admin_service() -> UserAdminService:
    """Provide a UserAdminService instance for RBAC and user administration."""
    return UserAdminService()


@users_router.get(
    "/me",
    status_code=status.HTTP_200_OK,
    response_model=CurrentUserProfileResponse,
    summary="Get current user profile and RBAC context",
    description="Return the authenticated user's profile, assigned roles, and permissions.",
)
def get_my_profile(
    authz: Annotated[
        AuthorizationContext,
        Depends(require_roles(RoleName.USER, RoleName.ADMIN)),
    ],
) -> CurrentUserProfileResponse:
    """Return the authenticated caller's profile paired with trusted RBAC context."""
    return CurrentUserProfileResponse(
        id=authz.user.id,
        full_name=authz.user.full_name,
        email=authz.user.email,
        created_at=authz.user.created_at,
        roles=sorted(authz.roles),
        permissions=sorted(authz.permissions),
    )


@admin_router.get(
    "/roles",
    status_code=status.HTTP_200_OK,
    response_model=list[RoleResponse],
    dependencies=[
        Depends(require_roles(RoleName.ADMIN)),
        Depends(require_permissions(PermissionCode.ROLE_MANAGE)),
    ],
    summary="List RBAC roles",
    description="Return all configured RBAC roles (ADMIN only).",
)
def list_roles(
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[UserAdminService, Depends(get_user_admin_service)],
) -> list[RoleResponse]:
    """List RBAC roles for authorized administrators."""
    return service.list_roles(conn)


@admin_router.get(
    "/users",
    status_code=status.HTTP_200_OK,
    response_model=PaginatedResponse[AdminUserSummaryResponse],
    dependencies=[
        Depends(require_roles(RoleName.ADMIN)),
        Depends(require_permissions(PermissionCode.USER_MANAGE)),
    ],
    summary="List users and assigned roles",
    description="Return paginated user summaries with RBAC role assignments (ADMIN only).",
)
def list_users(
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[UserAdminService, Depends(get_user_admin_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> PaginatedResponse[AdminUserSummaryResponse]:
    """List users and their assigned roles for authorized administrators."""
    pagination = PaginationParams(page=page, page_size=page_size)
    return service.list_users(conn, pagination)


@admin_router.post(
    "/users/{user_id}/roles",
    status_code=status.HTTP_200_OK,
    response_model=RoleAssignmentResponse,
    dependencies=[
        Depends(require_permissions(PermissionCode.ROLE_MANAGE)),
    ],
    summary="Assign RBAC role to user",
    description="Assign a supported role to the target user (ADMIN only).",
)
def assign_user_role(
    user_id: UUID,
    payload: RoleAssignmentRequest,
    authz: Annotated[AuthorizationContext, Depends(require_roles(RoleName.ADMIN))],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[UserAdminService, Depends(get_user_admin_service)],
) -> RoleAssignmentResponse:
    """Assign an RBAC role to a target user."""
    return service.assign_user_role(
        conn,
        user_id,
        payload.role,
        actor_user_id=authz.user.id,
    )


@admin_router.delete(
    "/users/{user_id}/roles/{role_name}",
    status_code=status.HTTP_200_OK,
    response_model=RoleAssignmentResponse,
    dependencies=[
        Depends(require_permissions(PermissionCode.ROLE_MANAGE)),
    ],
    summary="Revoke RBAC role from user",
    description="Revoke an assigned role from the target user (ADMIN only).",
)
def revoke_user_role(
    user_id: UUID,
    role_name: RoleName,
    authz: Annotated[AuthorizationContext, Depends(require_roles(RoleName.ADMIN))],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[UserAdminService, Depends(get_user_admin_service)],
) -> RoleAssignmentResponse:
    """Revoke an RBAC role from a target user."""
    return service.revoke_user_role(
        conn,
        user_id,
        role_name,
        actor_user_id=authz.user.id,
    )
