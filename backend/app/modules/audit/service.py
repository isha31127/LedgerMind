from datetime import UTC, datetime
import ipaddress
import logging
from typing import Any
from uuid import UUID

import psycopg
from psycopg import Connection

from app.core.db_helpers import map_psycopg_error
from app.core.exceptions import ForbiddenOperationError
from app.core.logging_config import request_id_var, sanitize
from app.core.observability import get_trace_id
from app.modules.audit.repository import AuditRepository
from app.modules.audit.schema import (
    AuditActorType,
    AuditLogResponse,
    AuditOutcome,
    AuthEventResponse,
    AuthEventStatus,
    AuthEventType,
)
from app.schemas.pagination import PaginatedResponse, PaginationParams

logger = logging.getLogger(__name__)

_AUDIT_BLOCKED_KEYS = frozenset(
    {
        "password",
        "password_hash",
        "passwd",
        "token",
        "access_token",
        "refresh_token",
        "authorization",
        "jwt",
        "jwt_secret",
        "jwt_secret_key",
        "secret",
        "secret_key",
        "api_key",
        "account_number",
        "card_number",
        "cvv",
        "pin",
        "balance",
        "bank_balance",
        "amount",
        "transaction_amount",
        "description",
        "merchant",
        "financial_data",
    }
)


def _current_request_uuid() -> UUID | None:
    raw = request_id_var.get()
    if not raw or raw == "-":
        return None
    try:
        return UUID(raw)
    except (ValueError, TypeError):
        return None


def _normalize_ip_address(raw_ip: str | None) -> str | None:
    if not raw_ip:
        return None
    try:
        return str(ipaddress.ip_address(raw_ip.strip()))
    except ValueError:
        return None


def _sanitize_metadata(metadata: dict[str, Any] | None) -> dict[str, Any] | None:
    if metadata is None:
        return None
    cleaned: dict[str, Any] = {}
    for key, value in metadata.items():
        if key.lower() in _AUDIT_BLOCKED_KEYS:
            cleaned[key] = "[REDACTED]"
        elif isinstance(value, dict):
            cleaned[key] = _sanitize_metadata(value)
        elif isinstance(value, UUID):
            cleaned[key] = str(value)
        else:
            cleaned[key] = sanitize(value)
    return cleaned


class AuditService:
    """Append-only audit logging, authentication event tracking, and safe retrieval."""

    def __init__(self, repository: AuditRepository | None = None) -> None:
        self._repo = repository or AuditRepository()

    def record_audit_log(
        self,
        conn: Connection,
        *,
        actor_user_id: UUID | None,
        action: str,
        resource_type: str,
        resource_id: UUID | None = None,
        actor_type: AuditActorType = AuditActorType.USER,
        outcome: AuditOutcome = AuditOutcome.SUCCESS,
        metadata: dict[str, Any] | None = None,
        trace_id: str | None = None,
    ) -> None:
        """Append a sanitized audit record inside the caller's DB transaction."""
        safe_metadata = _sanitize_metadata(metadata)
        active_trace_id = trace_id or get_trace_id()
        self._repo.create_audit_log(
            conn,
            actor_user_id=actor_user_id,
            actor_type=actor_type,
            action=action[:100],
            resource_type=resource_type[:50],
            resource_id=resource_id,
            request_id=_current_request_uuid(),
            trace_id=active_trace_id[:64] if active_trace_id else None,
            outcome=outcome,
            metadata=safe_metadata,
            created_at=datetime.now(UTC),
        )

    def record_auth_event(
        self,
        conn: Connection,
        *,
        user_id: UUID | None,
        event_type: AuthEventType | str,
        status: AuthEventStatus | str,
        ip_address: str | None = None,
        user_agent: str | None = None,
        failure_reason: str | None = None,
        trace_id: str | None = None,
        commit: bool = False,
    ) -> None:
        """Append an authentication_events record, optionally committing standalone failures."""
        safe_ip = _normalize_ip_address(ip_address)
        safe_ua = user_agent[:500] if user_agent else None
        safe_reason = failure_reason[:255] if failure_reason else None
        active_trace_id = trace_id or get_trace_id()

        try:
            self._repo.create_auth_event(
                conn,
                user_id=user_id,
                event_type=str(event_type)[:50],
                status=str(status)[:20],
                ip_address=safe_ip,
                user_agent=safe_ua,
                failure_reason=safe_reason,
                request_id=_current_request_uuid(),
                trace_id=active_trace_id[:64] if active_trace_id else None,
                created_at=datetime.now(UTC),
            )
            if commit:
                conn.commit()
        except psycopg.Error as exc:
            if commit:
                conn.rollback()
                logger.warning(
                    "Failed to persist standalone authentication event (%s).",
                    type(exc).__name__,
                )
            else:
                raise

    def list_audit_logs(
        self,
        conn: Connection,
        pagination: PaginationParams,
        *,
        actor_user_id: UUID | None = None,
        action: str | None = None,
        resource_type: str | None = None,
    ) -> PaginatedResponse[AuditLogResponse]:
        """List paginated audit logs with safe non-sensitive serialization."""
        try:
            rows, total = self._repo.list_audit_logs(
                conn,
                actor_user_id=actor_user_id,
                action=action,
                resource_type=resource_type,
                limit=pagination.limit,
                offset=pagination.offset,
            )
        except psycopg.Error as exc:
            raise map_psycopg_error(exc) from None
        items = [AuditLogResponse.model_validate(row) for row in rows]
        return PaginatedResponse.create(
            items=items,
            total=total,
            page=pagination.page,
            page_size=pagination.page_size,
        )

    def list_auth_events(
        self,
        conn: Connection,
        pagination: PaginationParams,
        *,
        user_id: UUID | None = None,
        event_type: str | None = None,
        status: str | None = None,
    ) -> PaginatedResponse[AuthEventResponse]:
        """List paginated authentication events."""
        try:
            rows, total = self._repo.list_auth_events(
                conn,
                user_id=user_id,
                event_type=event_type,
                status=status,
                limit=pagination.limit,
                offset=pagination.offset,
            )
        except psycopg.Error as exc:
            raise map_psycopg_error(exc) from None
        items = [AuthEventResponse.model_validate(row) for row in rows]
        return PaginatedResponse.create(
            items=items,
            total=total,
            page=pagination.page,
            page_size=pagination.page_size,
        )

    @staticmethod
    def forbid_modification() -> None:
        """Enforce append-only immutability on audit and authentication logs."""
        raise ForbiddenOperationError(
            "Audit and authentication records are append-only and cannot be modified or deleted."
        )
