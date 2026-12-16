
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
from app.core.config import settings
from app.modules.investments.provider import (
    AlphaVantageProvider,
    InvestmentProviderError,
)
from app.modules.investments.schema import (
    InvestmentResearchRetrieveRequest,
    InvestmentResearchRetrieveResponse,
    InvestmentMarketData,
)

logger = logging.getLogger(__name__)


class InvestmentDatabaseError(Exception):
    """Raised when an investment research database operation fails."""


class InvestmentResearchNotFoundError(Exception):
    """Raised when a research record is unavailable to the user."""


class InvestmentResearchService:
    
    def __init__(self, provider: AlphaVantageProvider | None = None):
        api_key = (
            settings.alpha_vantage_api_key.get_secret_value()
            if settings.alpha_vantage_api_key
            else None
        )

        self.provider = provider or AlphaVantageProvider(api_key)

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


    def retrieve_market_research(
        self,
        conn: Connection,
        user_id: UUID,
        payload: InvestmentResearchRetrieveRequest,
    ) -> InvestmentResearchRetrieveResponse:
        """Retrieve market data and persist the research record."""

        market_data = InvestmentMarketData.model_validate(
            self.provider.fetch_market_data(
                ticker_symbol=payload.ticker_symbol,
                asset_class=payload.asset_class,
            )
        )

        market_data_json = market_data.model_dump(mode="json")

        freshness_description = (
            "live spot price"
            if market_data.data_freshness == "live_spot"
            else "latest available end-of-day quote"
        )

        research_data = {
            "ticker_symbol": market_data.ticker_symbol,
            "asset_name": None,
            "asset_class": market_data.asset_class,
            "sentiment": "not_assessed",
            "summary": (
                f"{freshness_description.capitalize()} retrieved from "
                f"{market_data.provider}. No investment sentiment analysis "
                "or investment recommendation was generated."
            ),
            "research_source": {
                "provider": market_data.provider,
                "endpoint": market_data.source_endpoint,
                "retrieved_at": market_data.retrieved_at.isoformat(),
                "price_date": (
                    market_data.price_date.isoformat()
                    if market_data.price_date
                    else None
                ),
                "market_data": market_data_json,
            },
        }

        try:
            record = repository.create_research(
                conn=conn,
                user_id=user_id,
                research_data=research_data,
            )
        except PsycopgError as exc:
            logger.error(
                "Database error while saving retrieved investment research: %s",
                type(exc).__name__,
            )
            raise InvestmentDatabaseError from None

        return InvestmentResearchRetrieveResponse(
            research=record,
            market_data=market_data,
        )
