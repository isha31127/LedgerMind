from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel


class AuditActorType(StrEnum):
    """Allowed actor classifications in audit_logs."""

    USER = "USER"
    ADMIN = "ADMIN"
    SYSTEM = "SYSTEM"


class AuditOutcome(StrEnum):
    """Allowed execution outcomes recorded in audit_logs."""

    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    DENIED = "DENIED"


class AuthEventType(StrEnum):
    """Supported authentication event categories in authentication_events."""

    LOGIN = "LOGIN"
    REGISTRATION = "REGISTRATION"
    LOGOUT = "LOGOUT"


class AuthEventStatus(StrEnum):
    """Supported statuses in authentication_events."""

    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"


class AuditLogResponse(BaseModel):
    """Read-only representation of an audit_logs entry."""

    id: UUID
    actor_user_id: UUID | None = None
    actor_type: AuditActorType
    action: str
    resource_type: str
    resource_id: UUID | None = None
    request_id: UUID | None = None
    trace_id: str | None = None
    outcome: AuditOutcome
    metadata: dict[str, Any] | None = None
    created_at: datetime


class AuthEventResponse(BaseModel):
    """Read-only representation of an authentication_events entry."""

    id: UUID
    user_id: UUID | None = None
    event_type: str
    status: str
    ip_address: str | None = None
    user_agent: str | None = None
    failure_reason: str | None = None
    request_id: UUID | None = None
    trace_id: str | None = None
    created_at: datetime
