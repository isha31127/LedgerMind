from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.enums import CategoryTransactionType
from app.schemas.validators import RequestSchema, stripped_string

CategoryName = stripped_string(60)


class CategoryCreate(RequestSchema):
    """Request schema for creating a transaction category."""

    user_id: UUID | None = None
    name: CategoryName
    transaction_type: CategoryTransactionType
    is_system: bool = False


class CategoryUpdate(RequestSchema):
    """Request schema for partially updating a transaction category."""

    name: CategoryName = Field(default=None)
    transaction_type: CategoryTransactionType = Field(default=None)


class CategoryResponse(BaseModel):
    """Response schema representing a persisted transaction category record."""

    id: UUID
    user_id: UUID | None = None
    name: str
    transaction_type: CategoryTransactionType
    is_system: bool
    created_at: datetime
