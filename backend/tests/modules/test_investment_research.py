
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.modules.investments.provider import (
    AlphaVantageProvider,
    InvestmentProviderRateLimitError,
    UnsupportedInvestmentAssetError,
)
from app.modules.investments.schema import InvestmentResearchRetrieveRequest


def test_equity_quote_normalization(monkeypatch):
    def mock_get(*args, **kwargs):
        class Response:
            def raise_for_status(self):
                pass

            def json(self):
                return {
                    "Global Quote": {
                        "01. symbol": "IBM",
                        "02. open": "250.00",
                        "03. high": "255.00",
                        "04. low": "249.00",
                        "05. price": "253.50",
                        "06. volume": "100000",
                        "07. latest trading day": "2026-12-15",
                        "08. previous close": "250.00",
                        "09. change": "3.50",
                        "10. change percent": "1.40%",
                    }
                }

        return Response()

    monkeypatch.setattr(
        "app.modules.investments.provider.httpx.get",
        mock_get,
    )

    provider = AlphaVantageProvider("test-key")
    result = provider.fetch_market_data("IBM", "equity")

    assert result["price"] == 253.50
    assert result["ticker_symbol"] == "IBM"
    assert result["data_freshness"] == "end_of_day"
    assert result["volume"] == 100000


def test_gold_spot_retrieval(monkeypatch):
    def mock_get(*args, **kwargs):
        class Response:
            def raise_for_status(self):
                pass

            def json(self):
                return {
                    "symbol": "GOLD",
                    "price": "4300.50",
                    "currency": "USD",
                    "timestamp": "2026-12-16T10:00:00Z",
                }

        return Response()

    monkeypatch.setattr(
        "app.modules.investments.provider.httpx.get",
        mock_get,
    )

    provider = AlphaVantageProvider("test-key")
    result = provider.fetch_market_data("GOLD", "gold")

    assert result["price"] == 4300.50
    assert result["data_freshness"] == "live_spot"
    assert result["currency"] == "USD"


def test_index_is_rejected():
    provider = AlphaVantageProvider("test-key")

    with pytest.raises(UnsupportedInvestmentAssetError):
        provider.fetch_market_data("SPX", "index")


def test_provider_rate_limit(monkeypatch):
    def mock_get(*args, **kwargs):
        class Response:
            def raise_for_status(self):
                pass

            def json(self):
                return {
                    "Note": "API call frequency exceeded."
                }

        return Response()

    monkeypatch.setattr(
        "app.modules.investments.provider.httpx.get",
        mock_get,
    )

    provider = AlphaVantageProvider("test-key")

    with pytest.raises(InvestmentProviderRateLimitError):
        provider.fetch_market_data("IBM", "equity")


def test_research_request_normalizes_symbol():
    request = InvestmentResearchRetrieveRequest(
        ticker_symbol=" ibm ",
        asset_class="equity",
    )

    assert request.ticker_symbol == "IBM"
