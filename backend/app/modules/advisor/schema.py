
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field,field_validator


AdvisorRole = Literal["user", "assistant", "tool"]
SessionStatus = Literal["active", "archived", "closed"]

InsightSourceModule = Literal[
    "expense",
    "budget",
    "investment",
    "goal",
]

InsightStatus = Literal[
    "new",
    "dismissed",
    "approved",
    "completed",
]


class AdvisorSessionCreate(BaseModel):
    session_title: str | None = Field(
        default=None,
        max_length=200
    )


class AdvisorSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    session_title: str | None
    status: SessionStatus
    created_at: datetime
    updated_at: datetime


class AdvisorSessionStatusUpdate(BaseModel):
    status: SessionStatus    


class AdvisorMessageCreate(BaseModel):
    content: str = Field(min_length=1)


class AdvisorMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    session_id: UUID
    role: AdvisorRole
    content: str
    agent_name: str | None
    tool_name: str | None
    metadata: dict[str, Any] | None
    created_at: datetime
    execution_id: UUID | None = None


class AdvisorInsightResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    source_module: InsightSourceModule
    insight_type: str
    title: str
    description: str | None
    recommendation: str
    action_payload: dict[str, Any] | None
    status: InsightStatus
    created_at: datetime

class AdvisorChatRequest(BaseModel):
    session_id: UUID | None = None

    question: str = Field(
        min_length=1,
        max_length=5000,
    )
    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Question cannot contain only whitespace.")

        return value.strip()


class AdvisorChatResponse(BaseModel):
    session_id: UUID
    trace_id: str
    answer: str
