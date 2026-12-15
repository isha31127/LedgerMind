
import pytest
from pydantic import BaseModel, ValidationError
from typing import Literal

from app.modules.advisor.schema import (
    AdvisorSessionCreate,
    AdvisorMessageCreate,
)


class AdvisorRoleTestModel(BaseModel):
    role: Literal["user", "assistant", "tool"]


def test_create_session_with_title():
    session = AdvisorSessionCreate(session_title="Investment Planning")
    assert session.session_title == "Investment Planning"


def test_create_session_without_title():
    session = AdvisorSessionCreate()
    assert session.session_title is None


def test_session_title_max_length():
    with pytest.raises(ValidationError):
        AdvisorSessionCreate(session_title="A" * 201)


def test_create_message():
    message = AdvisorMessageCreate(content="Analyze my expenses")
    assert message.content == "Analyze my expenses"


def test_empty_message_is_invalid():
    with pytest.raises(ValidationError):
        AdvisorMessageCreate(content="")


def test_valid_advisor_roles():
    assert AdvisorRoleTestModel(role="user").role == "user"
    assert AdvisorRoleTestModel(role="assistant").role == "assistant"
    assert AdvisorRoleTestModel(role="tool").role == "tool"


def test_invalid_advisor_role():
    with pytest.raises(ValidationError):
        AdvisorRoleTestModel(role="admin")
