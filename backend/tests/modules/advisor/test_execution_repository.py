import pytest

from app.modules.advisor.repository import (
    validate_execution_type,
    validate_final_status,
)


def test_valid_execution_types():
    validate_execution_type("AGENT")
    validate_execution_type("TOOL")


def test_invalid_execution_type():
    with pytest.raises(ValueError):
        validate_execution_type("UNKNOWN")


def test_valid_final_statuses():
    validate_final_status("SUCCESS")
    validate_final_status("FAILED")


def test_running_cannot_be_used_as_final_status():
    with pytest.raises(ValueError):
        validate_final_status("RUNNING")


def test_invalid_final_status():
    with pytest.raises(ValueError):
        validate_final_status("PENDING")