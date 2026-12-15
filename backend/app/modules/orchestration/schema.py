
from enum import Enum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class AgentName(str, Enum):
    EXPENSE_ANALYSIS = "expense_analysis"
    BUDGET_PLANNING = "budget_planning"
    INVESTMENT_RESEARCH = "investment_research"
    FINANCIAL_GOAL = "financial_goal"
    FINANCIAL_ADVISOR = "financial_advisor"


class ExecutionStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    PARTIALLY_COMPLETED = "PARTIALLY_COMPLETED"
    FAILED = "FAILED"


class AgentResult(BaseModel):
    agent_name: AgentName
    status: str
    output: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class OrchestrationRequest(BaseModel):
    message: str = Field(min_length=1, max_length=5000)

    # Optional explicit execution plan.
    agents: list[AgentName] | None = None

    # Additional request-specific information.
    input_data: dict[str, Any] = Field(default_factory=dict)


class OrchestrationResponse(BaseModel):
    execution_id: UUID
    status: ExecutionStatus
    executed_agents: list[AgentResult]
    final_response: dict[str, Any] = Field(default_factory=dict)
