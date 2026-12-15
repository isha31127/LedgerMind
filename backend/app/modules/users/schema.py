from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.core.authorization import RoleName
from app.schemas.validators import RequestSchema


class CurrentUserProfileResponse(BaseModel):
    """Authenticated caller identity paired with trusted RBAC roles and permissions."""

    id: UUID
    full_name: str
    email: str
    created_at: datetime
    roles: list[str]
    permissions: list[str]


class RoleResponse(BaseModel):
    """Public representation of a defined RBAC role."""

    id: UUID
    name: str
    description: str | None = None
    created_at: datetime


class AdminUserSummaryResponse(BaseModel):
    """Non-sensitive user metadata and role assignments for admin listings."""

    id: UUID
    full_name: str
    email: str
    created_at: datetime
    roles: list[str]


class RoleAssignmentRequest(RequestSchema):
    """Request schema for assigning an RBAC role to a user."""

    role: RoleName


class RoleAssignmentResponse(BaseModel):
    """Response returned after assigning or revoking a user's RBAC role."""

    user_id: UUID
    roles: list[str]
    message: str
