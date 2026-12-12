
import logging
from math import ceil
from typing import Any
from uuid import UUID

from psycopg import Connection, Error as PsycopgError

from app.modules.investments import repository
from app.modules.investments.schema import (
    InvestmentResearchCreate,
    InvestmentResearchFilters,
    InvestmentResearchListResponse,
)

logger = logging.getLogger(__name__)


class InvestmentDatabaseError(Exception):
    """Raised when an investment research database operation fails."""


class InvestmentResearchNotFoundError(Exception):
    """Raised when a research record is unavailable to the user."""


class InvestmentResearchService:

    def create_research(
        self,
        conn: Connection,
        user_id: UUID,
        payload: InvestmentResearchCreate,
    ) -> dict[str, Any]:
        try:
            return repository.create_research(
                conn=conn,
                user_id=user_id,
                research_data=payload.model_dump(),
            )
        except PsycopgError as exc:
            logger.error(
                "Database error while creating investment research: %s",
                type(exc).__name__,
            )
            raise InvestmentDatabaseError from None

    def get_research(
        self,
        conn: Connection,
        research_id: UUID,
        user_id: UUID,
    ) -> dict[str, Any]:
        try:
            record = repository.get_research(
                conn=conn,
                research_id=research_id,
                user_id=user_id,
            )
        except PsycopgError as exc:
            logger.error(
                "Database error while retrieving investment research: %s",
                type(exc).__name__,
            )
            raise InvestmentDatabaseError from None

        if record is None:
            raise InvestmentResearchNotFoundError

        return record

    def list_research(
        self,
        conn: Connection,
        user_id: UUID,
        filters: InvestmentResearchFilters,
    ) -> InvestmentResearchListResponse:
        try:
            records, total = repository.list_research(
                conn=conn,
                user_id=user_id,
                filters=filters.model_dump(),
            )
        except PsycopgError as exc:
            logger.error(
                "Database error while listing investment research: %s",
                type(exc).__name__,
            )
            raise InvestmentDatabaseError from None

        total_pages = ceil(total / filters.page_size) if total else 0

        return InvestmentResearchListResponse(
            items=records,
            total=total,
            page=filters.page,
            page_size=filters.page_size,
            total_pages=total_pages,
        )
