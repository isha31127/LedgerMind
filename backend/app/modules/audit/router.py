from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from psycopg import Connection

from app.core.authorization import PermissionCode, RoleName, require_permissions, require_roles
from app.core.dependencies import get_current_user
from app.db.connection import get_db_connection
from app.modules.audit.schema import AuditLogResponse, AuthEventResponse
from app.modules.audit.service import AuditService
from app.modules.auth.schema import UserResponse
from app.schemas.pagination import PaginatedResponse, PaginationParams

router = APIRouter(prefix="/audit", tags=["Audit Logs"])


def get_audit_service() -> AuditService:
    """Provide an AuditService instance for audit log routes."""
    return AuditService()


@router.get(
    "/logs",
    status_code=status.HTTP_200_OK,
    response_model=PaginatedResponse[AuditLogResponse],
    dependencies=[
        Depends(require_roles(RoleName.ADMIN)),
        Depends(require_permissions(PermissionCode.LOGS_READ)),
    ],
    summary="List audit logs",
    description="Return paginated append-only audit log records (ADMIN + logs:read only).",
)
def list_audit_logs(
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[AuditService, Depends(get_audit_service)],
    actor_user_id: UUID | None = Query(default=None),
    action: str | None = Query(default=None),
    resource_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> PaginatedResponse[AuditLogResponse]:
    """Retrieve paginated audit logs for authorized administrators."""
    pagination = PaginationParams(page=page, page_size=page_size)
    return service.list_audit_logs(
        conn,
        pagination,
        actor_user_id=actor_user_id,
        action=action,
        resource_type=resource_type,
    )


@router.get(
    "/auth-events",
    status_code=status.HTTP_200_OK,
    response_model=PaginatedResponse[AuthEventResponse],
    dependencies=[
        Depends(require_roles(RoleName.ADMIN)),
        Depends(require_permissions(PermissionCode.LOGS_READ)),
    ],
    summary="List authentication events",
    description="Return paginated append-only authentication event records (ADMIN + logs:read only).",
)
def list_auth_events(
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[AuditService, Depends(get_audit_service)],
    user_id: UUID | None = Query(default=None),
    event_type: str | None = Query(default=None),
    event_status: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> PaginatedResponse[AuthEventResponse]:
    """Retrieve paginated authentication events for authorized administrators."""
    pagination = PaginationParams(page=page, page_size=page_size)
    return service.list_auth_events(
        conn,
        pagination,
        user_id=user_id,
        event_type=event_type,
        status=event_status,
    )


@router.api_route(
    "/logs/{audit_id}",
    methods=["PUT", "PATCH", "DELETE"],
    include_in_schema=False,
)
def reject_audit_log_mutation(
    audit_id: UUID,
    _current_user: Annotated[UserResponse, Depends(get_current_user)],
    service: Annotated[AuditService, Depends(get_audit_service)],
) -> None:
    """Block modification or deletion of immutable audit records."""
    service.forbid_modification()


@router.api_route(
    "/auth-events/{event_id}",
    methods=["PUT", "PATCH", "DELETE"],
    include_in_schema=False,
)
def reject_auth_event_mutation(
    event_id: UUID,
    _current_user: Annotated[UserResponse, Depends(get_current_user)],
    service: Annotated[AuditService, Depends(get_audit_service)],
) -> None:
    """Block modification or deletion of immutable authentication events."""
    service.forbid_modification()
