
import pytest
from uuid import uuid4

from app.modules.orchestration.schema import (
    AgentName,
    ExecutionStatus,
)
from app.modules.orchestration.registry import AgentRegistry
from app.modules.orchestration.executor import AgentExecutor
from app.modules.orchestration.service import AgentOrchestrator


# -------------------------------------------------
# Mock Agent
# -------------------------------------------------

class MockAgent:

    def __init__(self, output=None, should_fail=False):
        self.output = output or {}
        self.should_fail = should_fail
        self.received_context = None
        self.call_count = 0

    async def execute(
        self,
        message,
        input_data,
        context,
    ):
        self.call_count += 1
        self.received_context = context

        if self.should_fail:
            raise RuntimeError("Mock agent execution failed")

        return self.output


# -------------------------------------------------
# Fake Repository
# -------------------------------------------------

class FakeOrchestrationRepository:

    def __init__(self):
        self.executions = []
        self.completed_executions = []

    def create_execution(
        self,
        user_id,
        agent_name,
        execution_type,
        parent_execution_id=None,
        trace_id=None,
        metadata=None,
    ):
        execution_id = uuid4()

        self.executions.append({
            "id": execution_id,
            "user_id": user_id,
            "agent_name": agent_name,
            "execution_type": execution_type,
            "parent_execution_id": parent_execution_id,
            "trace_id": trace_id,
            "metadata": metadata,
        })

        return execution_id

    def complete_execution(
        self,
        execution_id,
        status,
        metadata=None,
        error_code=None,
        error_message=None,
    ):
        self.completed_executions.append({
            "execution_id": execution_id,
            "status": status,
            "metadata": metadata,
            "error_code": error_code,
            "error_message": error_message,
        })

        return True


# -------------------------------------------------
# Test Fixture
# -------------------------------------------------

@pytest.fixture
def setup_orchestrator():

    registry = AgentRegistry()

    expense_agent = MockAgent({
        "total_expenses": 25000
    })

    budget_agent = MockAgent({
        "recommended_budget": 22000
    })

    investment_agent = MockAgent({
        "investment_options": ["Mutual Funds"]
    })

    goal_agent = MockAgent({
        "target_amount": 100000
    })

    advisor_agent = MockAgent({
        "recommendation": "Review monthly spending"
    })

    registry.register(
        AgentName.EXPENSE_ANALYSIS,
        expense_agent,
    )

    registry.register(
        AgentName.BUDGET_PLANNING,
        budget_agent,
    )

    registry.register(
        AgentName.INVESTMENT_RESEARCH,
        investment_agent,
    )

    registry.register(
        AgentName.FINANCIAL_GOAL,
        goal_agent,
    )

    registry.register(
        AgentName.FINANCIAL_ADVISOR,
        advisor_agent,
    )

    executor = AgentExecutor(registry)

    repository = FakeOrchestrationRepository()

    orchestrator = AgentOrchestrator(
        registry=registry,
        executor=executor,
        repository=repository,
    )

    return {
        "orchestrator": orchestrator,
        "repository": repository,
        "expense_agent": expense_agent,
        "budget_agent": budget_agent,
        "investment_agent": investment_agent,
        "goal_agent": goal_agent,
        "advisor_agent": advisor_agent,
        "registry": registry,
    }


# -------------------------------------------------
# 1. Agent Routing Tests
# -------------------------------------------------

def test_expense_analysis_routing(setup_orchestrator):

    orchestrator = setup_orchestrator["orchestrator"]

    agents = orchestrator.select_agents(
        "Analyze my monthly expenses"
    )

    assert agents == [
        AgentName.EXPENSE_ANALYSIS
    ]


def test_budget_planning_routing(setup_orchestrator):

    orchestrator = setup_orchestrator["orchestrator"]

    agents = orchestrator.select_agents(
        "Help me create a monthly budget"
    )

    assert agents == [
        AgentName.EXPENSE_ANALYSIS,
        AgentName.BUDGET_PLANNING,
    ]


def test_investment_routing(setup_orchestrator):

    orchestrator = setup_orchestrator["orchestrator"]

    agents = orchestrator.select_agents(
        "Research investment opportunities"
    )

    assert agents == [
        AgentName.INVESTMENT_RESEARCH
    ]


def test_goal_routing(setup_orchestrator):

    orchestrator = setup_orchestrator["orchestrator"]

    agents = orchestrator.select_agents(
        "Help me save for a car"
    )

    assert agents == [
        AgentName.FINANCIAL_GOAL,
        AgentName.BUDGET_PLANNING,
    ]


def test_overall_financial_review_routing(setup_orchestrator):

    orchestrator = setup_orchestrator["orchestrator"]

    agents = orchestrator.select_agents(
        "Give me an overall financial review"
    )

    assert agents == [
        AgentName.EXPENSE_ANALYSIS,
        AgentName.BUDGET_PLANNING,
        AgentName.INVESTMENT_RESEARCH,
        AgentName.FINANCIAL_GOAL,
        AgentName.FINANCIAL_ADVISOR,
    ]


# -------------------------------------------------
# 2. Sequential Execution Tests
# -------------------------------------------------

@pytest.mark.asyncio
async def test_budget_workflow_sequence(setup_orchestrator):

    orchestrator = setup_orchestrator["orchestrator"]

    user_id = uuid4()

    response = await orchestrator.execute_workflow(
        user_id=user_id,
        message="Create my monthly budget",
    )

    assert response.status == ExecutionStatus.COMPLETED

    assert [
        result.agent_name
        for result in response.executed_agents
    ] == [
        AgentName.EXPENSE_ANALYSIS,
        AgentName.BUDGET_PLANNING,
    ]

    assert setup_orchestrator["expense_agent"].call_count == 1

    assert setup_orchestrator["budget_agent"].call_count == 1


# -------------------------------------------------
# 3. Shared Execution Context Test
# -------------------------------------------------

@pytest.mark.asyncio
async def test_execution_context_shares_outputs(setup_orchestrator):

    orchestrator = setup_orchestrator["orchestrator"]

    user_id = uuid4()

    await orchestrator.execute_workflow(
        user_id=user_id,
        message="Create my monthly budget",
    )

    budget_agent = setup_orchestrator["budget_agent"]

    received_context = budget_agent.received_context

    assert received_context is not None

    assert received_context["agent_outputs"][
        "expense_analysis"
    ] == {
        "total_expenses": 25000
    }


# -------------------------------------------------
# 4. Agent Failure Handling Test
# -------------------------------------------------

@pytest.mark.asyncio
async def test_agent_failure_does_not_stop_workflow(setup_orchestrator):

    orchestrator = setup_orchestrator["orchestrator"]

    expense_agent = setup_orchestrator["expense_agent"]

    expense_agent.should_fail = True

    response = await orchestrator.execute_workflow(
        user_id=uuid4(),
        message="Analyze expenses and create a budget",
        agents=[
            AgentName.EXPENSE_ANALYSIS,
            AgentName.BUDGET_PLANNING,
        ],
    )

    assert response.status == ExecutionStatus.PARTIALLY_COMPLETED

    assert response.executed_agents[0].status == "FAILED"

    assert response.executed_agents[1].status == "COMPLETED"

    assert setup_orchestrator["budget_agent"].call_count == 1


# -------------------------------------------------
# 5. All Agents Failure Test
# -------------------------------------------------

@pytest.mark.asyncio
async def test_all_agents_failure(setup_orchestrator):

    orchestrator = setup_orchestrator["orchestrator"]

    setup_orchestrator["expense_agent"].should_fail = True

    setup_orchestrator["budget_agent"].should_fail = True

    response = await orchestrator.execute_workflow(
        user_id=uuid4(),
        message="Analyze expenses and create a budget",
        agents=[
            AgentName.EXPENSE_ANALYSIS,
            AgentName.BUDGET_PLANNING,
        ],
    )

    assert response.status == ExecutionStatus.FAILED

    assert all(
        result.status == "FAILED"
        for result in response.executed_agents
    )


# -------------------------------------------------
# 6. Execution Plan Validation Tests
# -------------------------------------------------

def test_duplicate_agents_rejected(setup_orchestrator):

    orchestrator = setup_orchestrator["orchestrator"]

    with pytest.raises(ValueError):

        orchestrator.validate_plan([
            AgentName.EXPENSE_ANALYSIS,
            AgentName.EXPENSE_ANALYSIS,
        ])


def test_unregistered_agent_rejected(setup_orchestrator):

    orchestrator = setup_orchestrator["orchestrator"]

    registry = AgentRegistry()

    executor = AgentExecutor(registry)

    empty_orchestrator = AgentOrchestrator(
        registry=registry,
        executor=executor,
        repository=setup_orchestrator["repository"],
    )

    with pytest.raises(ValueError, match="Agent unavailable"):

        empty_orchestrator.validate_plan([
            AgentName.EXPENSE_ANALYSIS
        ])


# -------------------------------------------------
# 7. Parent-Child Execution Tracking Test
# -------------------------------------------------

@pytest.mark.asyncio
async def test_parent_child_execution_tracking(setup_orchestrator):

    orchestrator = setup_orchestrator["orchestrator"]

    repository = setup_orchestrator["repository"]

    await orchestrator.execute_workflow(
        user_id=uuid4(),
        message="Create my monthly budget",
    )

    # One parent + two child execution records.
    assert len(repository.executions) == 3

    parent = repository.executions[0]

    assert parent["execution_type"] == "ORCHESTRATION"

    children = repository.executions[1:]

    for child in children:

        assert child["execution_type"] == "AGENT"

        assert child["parent_execution_id"] == parent["id"]

    # Two child completion updates + one parent update.
    assert len(repository.completed_executions) == 3


# -------------------------------------------------
# 8. Explicit Execution Plan Test
# -------------------------------------------------

@pytest.mark.asyncio
async def test_explicit_execution_plan(setup_orchestrator):

    orchestrator = setup_orchestrator["orchestrator"]

    response = await orchestrator.execute_workflow(
        user_id=uuid4(),
        message="Run selected agents",
        agents=[
            AgentName.INVESTMENT_RESEARCH,
        ],
    )

    assert response.status == ExecutionStatus.COMPLETED

    assert len(response.executed_agents) == 1

    assert (
        response.executed_agents[0].agent_name
        == AgentName.INVESTMENT_RESEARCH
    )
