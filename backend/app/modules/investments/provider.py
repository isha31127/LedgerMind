import logging
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

logger = logging.getLogger(__name__)

ALPHA_VANTAGE_URL = "https://www.alphavantage.co/query"


class InvestmentProviderError(Exception):
    """Base error for investment data provider failures."""

class InvestmentProviderConfigurationError(InvestmentProviderError):
    """Raised when the provider API key is missing."""

class InvestmentDataNotFoundError(InvestmentProviderError):
    """Raised when the requested investment data is unavailable."""

class InvestmentProviderRateLimitError(InvestmentProviderError):
    """Raised when the provider request limit is exceeded."""

class UnsupportedInvestmentAssetError(InvestmentProviderError):
    """Raised when the provider does not support the requested asset."""

class InvestmentProviderUnavailableError(InvestmentProviderError):
    """Raised when the external provider cannot be reached."""

class AlphaVantageProvider:
    """Retrieve investment market data from Alpha Vantage."""

    def __init__(self, api_key: str | None) -> None:
        self.api_key = api_key

    @staticmethod
    def _decimal(value: Any) -> Decimal | None:
        if value in (None, "", "None"):
            return None

        try:
            return Decimal(str(value).replace("%", "").replace(",", ""))
        except (InvalidOperation, ValueError):
            return None

    def _request(self, params: dict[str, str]) -> dict[str, Any]:
        if not self.api_key:
            raise InvestmentProviderConfigurationError(
                "Investment data provider is not configured."
            )

        request_params = {
            **params,
            "apikey": self.api_key,
        }

        try:
            response = httpx.get(
                ALPHA_VANTAGE_URL,
                params=request_params,
                timeout=15.0,
            )
            response.raise_for_status()
            data = response.json()

        except (httpx.HTTPError, ValueError) as exc:
            logger.warning(
                "Alpha Vantage request failed: %s",
                type(exc).__name__,
            )
            raise InvestmentProviderUnavailableError(
                "Investment data provider is temporarily unavailable."
            ) from None

        if not isinstance(data, dict):
            raise InvestmentProviderUnavailableError(
                "Invalid response from investment data provider."
            )

        provider_message = (
            data.get("Note")
            or data.get("Information")
            or data.get("Error Message")
        )

        if provider_message:
            message = str(provider_message).lower()

            if any(
                phrase in message
                for phrase in (
                    "call frequency",
                    "requests per day",
                    "api rate limit",
                    "rate limit",
                )
            ):
                raise InvestmentProviderRateLimitError(
                    "Investment data provider request limit exceeded."
                )

            if "invalid api call" in message:
                raise InvestmentDataNotFoundError(
                    "No investment data was found for the supplied symbol."
                )

            logger.warning(
                "Alpha Vantage returned an error response."
            )
            raise InvestmentProviderUnavailableError(
                "Investment data provider could not complete the request."
            )

        return data

    def fetch_market_data(
        self,
        ticker_symbol: str,
        asset_class: str,
    ) -> dict[str, Any]:
        """Fetch and normalize the latest supported market information."""

        retrieved_at = datetime.now(UTC)

        if asset_class == "gold":
            if ticker_symbol not in {"GOLD", "XAU"}:
                raise UnsupportedInvestmentAssetError(
                    "Use GOLD or XAU as the gold ticker symbol."
                )

            data = self._request(
                {
                    "function": "GOLD_SILVER_SPOT",
                    "symbol": "GOLD",
                }
            )

            price = self._decimal(data.get("price"))

            if price is None:
                raise InvestmentDataNotFoundError(
                    "Gold spot price is currently unavailable."
                )

            price_timestamp = None
            timestamp_value = data.get("timestamp")

            if timestamp_value:
                try:
                    price_timestamp = datetime.fromisoformat(
                        str(timestamp_value).replace("Z", "+00:00")
                    )
                except ValueError:
                    logger.warning(
                        "Alpha Vantage returned an invalid gold timestamp."
                    )

            return {
                "ticker_symbol": "GOLD",
                "asset_class": "gold",
                "price": price,
                "currency": data.get("currency", "USD"),
                "open": None,
                "high": None,
                "low": None,
                "previous_close": None,
                "change": None,
                "change_percent": None,
                "volume": None,
                "price_date": None,
                "price_timestamp": price_timestamp,
                "retrieved_at": retrieved_at,
                "data_freshness": "live_spot",
                "provider": "Alpha Vantage",
                "source_endpoint": "GOLD_SILVER_SPOT",
            }

        if asset_class == "index":
            raise UnsupportedInvestmentAssetError(
                "Index data requires an Alpha Vantage premium endpoint."
            )

        if asset_class not in {"equity", "mutual_fund"}:
            raise UnsupportedInvestmentAssetError(
                "The requested asset class is not supported."
            )

        data = self._request(
            {
                "function": "GLOBAL_QUOTE",
                "symbol": ticker_symbol,
            }
        )

        quote = data.get("Global Quote")

        if not isinstance(quote, dict) or not quote:
            raise InvestmentDataNotFoundError(
                "No market quote was found for this ticker."
            )

        price = self._decimal(quote.get("05. price"))

        if price is None:
            raise InvestmentDataNotFoundError(
                "The provider returned incomplete market price data."
            )

        price_date = None
        trading_day = quote.get("07. latest trading day")

        if trading_day:
            try:
                price_date = date.fromisoformat(trading_day)
            except ValueError:
                logger.warning(
                    "Alpha Vantage returned an invalid trading date."
                )

        return {
            "ticker_symbol": ticker_symbol,
            "asset_class": asset_class,
            "price": price,
            "currency": None,
            "open": self._decimal(quote.get("02. open")),
            "high": self._decimal(quote.get("03. high")),
            "low": self._decimal(quote.get("04. low")),
            "previous_close": self._decimal(
                quote.get("08. previous close")
            ),
            "change": self._decimal(quote.get("09. change")),
            "change_percent": self._decimal(
                quote.get("10. change percent")
            ),
            "volume": (
                int(quote["06. volume"])
                if quote.get("06. volume", "").isdigit()
                else None
            ),
            "price_date": price_date,
            "price_timestamp": None,
            "retrieved_at": retrieved_at,
            "data_freshness": "end_of_day",
            "provider": "Alpha Vantage",
            "source_endpoint": "GLOBAL_QUOTE",
        }