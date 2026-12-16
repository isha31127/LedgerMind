
from datetime import datetime, timezone, date
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


AssetClass = Literal["equity", "mutual_fund", "gold", "index"]
Sentiment = Literal[
    "bullish",
    "neutral",
    "bearish",
    "not_assessed",
]

class RequestSchema(BaseModel):
    """Base class for strict API request payloads."""

    model_config = ConfigDict(extra="forbid")


class InvestmentResearchCreate(RequestSchema):
    ticker_symbol: str = Field(min_length=1, max_length=30)
    asset_name: str | None = Field(default=None, max_length=150)
    asset_class: AssetClass
    sentiment: Sentiment
    summary: str = Field(min_length=1)
    research_source: dict[str, Any] | list[Any] | None = None

    @field_validator("ticker_symbol")
    @classmethod
    def validate_ticker_symbol(cls, value: str) -> str:
        value = value.strip().upper()

        if not value:
            raise ValueError("Ticker symbol cannot be empty.")

        return value

    @field_validator("asset_name")
    @classmethod
    def normalize_asset_name(cls, value: str | None) -> str | None:
        if value is None:
            return None

        value = value.strip()
        return value or None

    @field_validator("summary")
    @classmethod
    def validate_summary(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Summary cannot be empty.")

        return value

class InvestmentResearchResponse(BaseModel):
    """Investment research record returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    ticker_symbol: str
    asset_name: str | None
    asset_class: AssetClass
    sentiment: Sentiment
    summary: str
    research_source: dict[str, Any] | list[Any] | None
    researched_at: datetime


class InvestmentResearchListResponse(BaseModel):
    """Paginated investment research response."""

    items: list[InvestmentResearchResponse]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=100)
    total_pages: int = Field(ge=0)


class InvestmentResearchFilters(BaseModel):
    """Validated filters for listing research records."""

    model_config = ConfigDict(extra="forbid")

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)

    ticker_symbol: str | None = Field(default=None, min_length=1, max_length=30)
    asset_class: AssetClass | None = None
    sentiment: Sentiment | None = None

    start_date: datetime | None = None
    end_date: datetime | None = None

    @field_validator("ticker_symbol")
    @classmethod
    def normalize_ticker_filter(cls, value: str | None) -> str | None:
        return value.strip().upper() if value else None

    @field_validator("start_date", "end_date")
    @classmethod
    def require_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("Datetime values must include a timezone.")

        return value

    @model_validator(mode="after")
    def validate_date_range(self):
        if (
            self.start_date is not None
            and self.end_date is not None
            and self.start_date > self.end_date
        ):
            raise ValueError("start_date cannot be later than end_date.")

        return self


class InvestmentResearchRetrieveRequest(RequestSchema):
    """Request to retrieve external investment market data."""

    ticker_symbol: str = Field(min_length=1, max_length=30)
    asset_class: AssetClass

    @field_validator("ticker_symbol")
    @classmethod
    def normalize_ticker_symbol(cls, value: str) -> str:
        value = value.strip().upper()

        if not value:
            raise ValueError("Ticker symbol cannot be empty.")

        return value


class InvestmentMarketData(BaseModel):
    """Normalized market data returned by the external provider."""

    ticker_symbol: str
    asset_class: AssetClass
    price: Decimal
    currency: str | None = None

    open: Decimal | None = None
    high: Decimal | None = None
    low: Decimal | None = None
    previous_close: Decimal | None = None
    change: Decimal | None = None
    change_percent: Decimal | None = None
    volume: int | None = None

    price_date: date | None = None
    price_timestamp: datetime | None = None
    retrieved_at: datetime

    data_freshness: Literal["end_of_day", "live_spot"]
    provider: str
    source_endpoint: str


class InvestmentResearchRetrieveResponse(BaseModel):
    """Persisted research record and its retrieved market data."""

    research: InvestmentResearchResponse
    market_data: InvestmentMarketData
