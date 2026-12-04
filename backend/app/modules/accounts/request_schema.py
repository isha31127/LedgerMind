from decimal import Decimal
from uuid import UUID

from app.modules.accounts.schema import AccountCreate, AccountName
from app.schemas.enums import AccountType
from app.schemas.validators import CurrencyCode, Numeric15_2, RequestSchema


class AccountCreateRequest(RequestSchema):
    """Public HTTP request schema for creating an account without client-supplied user_id."""

    name: AccountName
    account_type: AccountType
    balance: Numeric15_2 = Decimal("0.00")
    currency: CurrencyCode = "INR"

    def to_create_schema(self, user_id: UUID) -> AccountCreate:
        """Bind the server-resolved authenticated user_id to produce AccountCreate."""
        return AccountCreate(
            user_id=user_id,
            name=self.name,
            account_type=self.account_type,
            balance=self.balance,
            currency=self.currency,
        )
