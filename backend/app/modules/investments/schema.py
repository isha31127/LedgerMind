
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


AssetClass = Literal[
    "equity",
    "mutual_fund",
    "gold",
    "index",
]

InvestmentSentiment = Literal[
    "bullish",
    "neutral",
    "bearish",
]


class InvestmentResearchCreate(BaseModel):
    ticker_symbol: str = Field(min_length=1, max_length=30)
    asset_name: str | None = Field(default=None, max_length=150)
    asset_class: AssetClass | None = None
    sentiment: InvestmentSentiment | None = None
    summary: str = Field(min_length=1)
    research_source: dict[str, Any] | None = None


class InvestmentResearchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    ticker_symbol: str
    asset_name: str | None
    asset_class: AssetClass | None
    sentiment: InvestmentSentiment | None
    summary: str
    research_source: dict[str, Any] | None
    researched_at: datetime
