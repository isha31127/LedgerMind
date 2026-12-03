from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.enums import AccountType
from app.schemas.validators import (
    CurrencyCode,
    Numeric15_2,
    RequestSchema,
    stripped_string,
)

AccountName = stripped_string(100)


class AccountCreate(RequestSchema):
    """Request schema for creating a financial account."""

    user_id: UUID
    name: AccountName
    account_type: AccountType
    balance: Numeric15_2 = Decimal("0.00")
    currency: CurrencyCode = "INR"


class AccountUpdate(RequestSchema):
    """Request schema for partially updating an existing account."""

    name: AccountName = Field(default=None)
    account_type: AccountType = Field(default=None)
    balance: Numeric15_2 = Field(default=None)
    currency: CurrencyCode = Field(default=None)


class AccountResponse(BaseModel):
    """Response schema representing a persisted account record."""

    id: UUID
    user_id: UUID
    name: str
    account_type: AccountType
    balance: Decimal
    currency: str
    created_at: datetime
