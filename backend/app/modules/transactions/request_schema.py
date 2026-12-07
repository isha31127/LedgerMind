from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.core.exceptions import BusinessValidationError
from app.modules.transactions.schema import MerchantName, TransactionCreate
from app.schemas.enums import TransactionSource, TransactionType
from app.schemas.validators import PositiveNumeric15_2, RequestSchema


class TransactionCreateRequest(RequestSchema):
    """Public HTTP request schema for creating a transaction without client-supplied user_id."""

    account_id: UUID
    statement_id: UUID | None = None
    category_id: UUID | None = None
    amount: PositiveNumeric15_2
    transaction_type: TransactionType
    merchant: MerchantName | None = None
    description: str | None = None
    transaction_date: datetime
    source: TransactionSource

    def to_create_schema(self, user_id: UUID) -> TransactionCreate:
        """Bind the server-resolved authenticated user_id to produce TransactionCreate."""
        return TransactionCreate(
            user_id=user_id,
            account_id=self.account_id,
            statement_id=self.statement_id,
            category_id=self.category_id,
            amount=self.amount,
            transaction_type=self.transaction_type,
            merchant=self.merchant,
            description=self.description,
            transaction_date=self.transaction_date,
            source=self.source,
        )


class TransactionFilterParams(BaseModel):
    """Supported filter query parameters for listing transactions."""

    account_id: UUID | None = None
    category_id: UUID | None = None
    transaction_type: TransactionType | None = None
    start_date: datetime | None = None
    end_date: datetime | None = None

    def validate_date_range(self) -> None:
        """Ensure start_date is not later than end_date when both are supplied."""
        if (
            self.start_date is not None
            and self.end_date is not None
            and self.start_date > self.end_date
        ):
            raise BusinessValidationError(
                "start_date cannot be later than end_date."
            )
