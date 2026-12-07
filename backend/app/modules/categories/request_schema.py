from uuid import UUID

from app.modules.categories.schema import CategoryCreate, CategoryName
from app.schemas.enums import CategoryTransactionType
from app.schemas.validators import RequestSchema


class CategoryCreateRequest(RequestSchema):
    """Public HTTP request schema for creating a user-owned custom category."""

    name: CategoryName
    transaction_type: CategoryTransactionType

    def to_create_schema(self, user_id: UUID) -> CategoryCreate:
        """Bind authenticated user_id and enforce is_system=False."""
        return CategoryCreate(
            user_id=user_id,
            name=self.name,
            transaction_type=self.transaction_type,
            is_system=False,
        )
