from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.enums import TransactionSource, TransactionType
from app.schemas.validators import (
    PositiveNumeric15_2,
    RequestSchema,
    stripped_string,
)

MerchantName = stripped_string(255, min_length=0)


class TransactionCreate(RequestSchema):
    """Request schema for creating a financial transaction."""

    user_id: UUID
    account_id: UUID
    statement_id: UUID | None = None
    category_id: UUID | None = None
    amount: PositiveNumeric15_2
    transaction_type: TransactionType
    merchant: MerchantName | None = None
    description: str | None = None
    transaction_date: datetime
    source: TransactionSource


class TransactionUpdate(RequestSchema):
    """Request schema for partially updating a financial transaction."""

    account_id: UUID = Field(default=None)
    statement_id: UUID | None = Field(default=None)
    category_id: UUID | None = Field(default=None)
    amount: PositiveNumeric15_2 = Field(default=None)
    transaction_type: TransactionType = Field(default=None)
    merchant: MerchantName | None = Field(default=None)
    description: str | None = Field(default=None)
    transaction_date: datetime = Field(default=None)
    source: TransactionSource = Field(default=None)


class TransactionResponse(BaseModel):
    """Response schema representing a persisted financial transaction record."""

    id: UUID
    user_id: UUID
    account_id: UUID
    statement_id: UUID | None = None
    category_id: UUID | None = None
    amount: Decimal
    transaction_type: TransactionType
    merchant: str | None = None
    description: str | None = None
    transaction_date: datetime
    source: TransactionSource
    created_at: datetime
