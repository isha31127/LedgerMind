
from datetime import datetime, timezone
from unittest.mock import patch
from uuid import uuid4

import pytest
from psycopg import OperationalError

from app.modules.investments.schema import (
    InvestmentResearchCreate,
    InvestmentResearchFilters,
)
from app.modules.investments.service import (
    InvestmentDatabaseError,
    InvestmentResearchNotFoundError,
    InvestmentResearchService,
)


@pytest.fixture
def service():
    return InvestmentResearchService()


@pytest.fixture
def user_id():
    return uuid4()


@pytest.fixture
def research_id():
    return uuid4()


@pytest.fixture
def research_payload():
    return InvestmentResearchCreate(
        ticker_symbol="reliance",
        asset_name="Reliance Industries",
        asset_class="equity",
        sentiment="bullish",
        summary="Positive business growth prospects.",
        research_source=[
            {
                "name": "Annual Report",
                "url": "https://example.com/report",
            }
        ],
    )


def test_create_research_success(
    service,
    user_id,
    research_payload,
):
    expected = {
        "id": uuid4(),
        "user_id": user_id,
        "ticker_symbol": "RELIANCE",
        "asset_name": "Reliance Industries",
        "asset_class": "equity",
        "sentiment": "bullish",
        "summary": "Positive business growth prospects.",
        "research_source": None,
        "researched_at": datetime.now(timezone.utc),
    }

    with patch(
        "app.modules.investments.service.repository.create_research",
        return_value=expected,
    ) as mock_create:
        result = service.create_research(
            conn=None,
            user_id=user_id,
            payload=research_payload,
        )

    assert result == expected
    mock_create.assert_called_once()


def test_create_research_database_error(
    service,
    user_id,
    research_payload,
):
    with patch(
        "app.modules.investments.service.repository.create_research",
        side_effect=OperationalError("database unavailable"),
    ):
        with pytest.raises(InvestmentDatabaseError):
            service.create_research(
                conn=None,
                user_id=user_id,
                payload=research_payload,
            )


def test_get_research_not_found(
    service,
    user_id,
    research_id,
):
    with patch(
        "app.modules.investments.service.repository.get_research",
        return_value=None,
    ):
        with pytest.raises(InvestmentResearchNotFoundError):
            service.get_research(
                conn=None,
                research_id=research_id,
                user_id=user_id,
            )


def test_list_research_success(service, user_id):
    filters = InvestmentResearchFilters(
        page=1,
        page_size=20,
        sentiment="bullish",
    )

    with patch(
        "app.modules.investments.service.repository.list_research",
        return_value=([], 0),
    ):
        result = service.list_research(
            conn=None,
            user_id=user_id,
            filters=filters,
        )

    assert result.items == []
    assert result.total == 0
    assert result.page == 1
    assert result.page_size == 20
    assert result.total_pages == 0


def test_ticker_symbol_is_normalized(research_payload):
    assert research_payload.ticker_symbol == "RELIANCE"


def test_invalid_asset_class_is_rejected():
    with pytest.raises(ValueError):
        InvestmentResearchCreate(
            ticker_symbol="RELIANCE",
            asset_class="crypto",
            sentiment="bullish",
            summary="Research summary.",
        )


def test_invalid_sentiment_is_rejected():
    with pytest.raises(ValueError):
        InvestmentResearchCreate(
            ticker_symbol="RELIANCE",
            asset_class="equity",
            sentiment="positive",
            summary="Research summary.",
        )


def test_unknown_request_field_is_rejected():
    with pytest.raises(ValueError):
        InvestmentResearchCreate(
            ticker_symbol="RELIANCE",
            asset_class="equity",
            sentiment="bullish",
            summary="Research summary.",
            user_id=str(uuid4()),
        )
