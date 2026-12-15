
import inspect
import logging
import time

from typing import Any
from uuid import UUID

from app.core.observability import get_span_id, get_trace_id

from app.modules.orchestration.repository import (
    OrchestrationRepository,
)
from app.modules.orchestration.context import ExecutionContext
from app.modules.orchestration.executor import AgentExecutor
from app.modules.orchestration.registry import AgentRegistry
from app.modules.orchestration.schema import (
    AgentName,
    AgentResult,
    ExecutionStatus,
    OrchestrationResponse,
)

from app.observability.metrics import record_agent_execution
from app.observability.tracing import start_span


logger = logging.getLogger(__name__)


class AgentOrchestrator:

    def __init__(
        self,
        registry: AgentRegistry,
        executor: AgentExecutor,
        repository: OrchestrationRepository,
    ):
        self.registry = registry
        self.executor = executor
        self.repository = repository

    def select_agents(
        self,
        message: str,
    ) -> list[AgentName]:

        message = message.lower()

        if any(word in message for word in [
            "overall",
            "complete financial",
            "financial review",
            "financial advice",
        ]):
            return [
                AgentName.EXPENSE_ANALYSIS,
                AgentName.BUDGET_PLANNING,
                AgentName.INVESTMENT_RESEARCH,
                AgentName.FINANCIAL_GOAL,
                AgentName.FINANCIAL_ADVISOR,
            ]

        if any(word in message for word in [
            "budget",
            "spending limit",
        ]):
            return [
                AgentName.EXPENSE_ANALYSIS,
                AgentName.BUDGET_PLANNING,
            ]

        if any(word in message for word in [
            "investment",
            "invest",
            "stocks",
        ]):
            return [AgentName.INVESTMENT_RESEARCH]

        if any(word in message for word in [
            "goal",
            "save for",
            "saving target",
        ]):
            return [
                AgentName.FINANCIAL_GOAL,
                AgentName.BUDGET_PLANNING,
            ]

        if any(word in message for word in [
            "expense",
            "spending",
            "transactions",
        ]):
            return [AgentName.EXPENSE_ANALYSIS]

        return [AgentName.FINANCIAL_ADVISOR]

    def validate_plan(
        self,
        agents: list[AgentName],
    ) -> None:

        if not agents:
            raise ValueError("Execution plan cannot be empty")

        if len(agents) != len(set(agents)):
            raise ValueError("Duplicate agents are not allowed")

        for agent_name in agents:
            if not self.registry.is_registered(agent_name):
                raise ValueError(
                    f"Agent unavailable: {agent_name.value}"
                )

    async def _execute_agent_operation(
        self,
        agent_name: AgentName,
        context: ExecutionContext,
    ) -> dict[str, Any]:
        """
        Execute one agent attempt.

        Exceptions propagate to execute_with_retry()
        so that the retry mechanism can handle them.
        """

        agent = self.registry.get(agent_name)

        result = agent.execute(
            message=context.message,
            input_data=context.input_data,
            context=context.to_dict(),
        )

        if inspect.isawaitable(result):
            result = await result

        if not isinstance(result, dict):
            raise TypeError(
                "Agent output must be a dictionary"
            )

        return result

    async def execute_workflow(
        self,
        user_id: UUID,
        message: str,
        input_data: dict | None = None,
        agents: list[AgentName] | None = None,
        trace_id: str | None = None,
    ) -> OrchestrationResponse:

        execution_plan = (
            agents if agents is not None
            else self.select_agents(message)
        )

        self.validate_plan(execution_plan)

        workflow_started = time.perf_counter()

        workflow_status_label = "FAILED"
        workflow_error_code: str | None = "ORCHESTRATION_ERROR"

        with start_span(
            "orchestration.execute_workflow",
            component="orchestration",
            attributes={
                "planned_agents": [
                    agent.value for agent in execution_plan
                ],
            },
        ):

            active_trace_id = trace_id or get_trace_id()
            active_span_id = get_span_id()

            # Create parent execution log.
            parent_id = self.repository.create_execution(
                user_id=user_id,
                agent_name="orchestrator",
                execution_type="ORCHESTRATION",
                trace_id=active_trace_id,
                metadata={
                    "message": message,
                    "planned_agents": [
                        agent.value for agent in execution_plan
                    ],
                },
            )

            context = ExecutionContext(
                user_id=user_id,
                message=message,
                input_data=input_data,
            )

            # Use persisted parent ID as workflow ID.
            context.execution_id = parent_id

            if active_trace_id:
                context.metadata["trace_id"] = active_trace_id

            if active_span_id:
                context.metadata["span_id"] = active_span_id

            results: list[AgentResult] = []

            try:
                for agent_name in execution_plan:

                    # Skip advisor if no upstream agent succeeded.
                    if (
                        agent_name == AgentName.FINANCIAL_ADVISOR
                        and len(execution_plan) > 1
                        and not context.agent_outputs
                    ):
                        result = AgentResult(
                            agent_name=agent_name,
                            status="SKIPPED",
                            error="No successful upstream agent outputs",
                        )

                        context.agent_results.append(result)
                        results.append(result)

                        continue

                    # Create child execution log.
                    child_id = self.repository.create_execution(
                        user_id=user_id,
                        agent_name=agent_name.value,
                        execution_type="AGENT",
                        parent_execution_id=parent_id,
                        trace_id=active_trace_id,
                        metadata={
                            "message": message,
                            "retry_attempts": 0,
                        },
                    )

                    # LM-35: Execute agent with retry handling.
                    retry_result = await self.executor.execute_with_retry(
                        agent_name=agent_name.value,
                        operation=lambda: self._execute_agent_operation(
                            agent_name,
                            context,
                        ),
                    )

                    attempts = retry_result["attempts"]
                    failure_reason = retry_result["failure_reason"]

                    if retry_result["status"] == "COMPLETED":
                        result = AgentResult(
                            agent_name=agent_name,
                            status="COMPLETED",
                            output=retry_result["result"],
                        )
                    else:
                        result = AgentResult(
                            agent_name=agent_name,
                            status="FAILED",
                            error=failure_reason,
                        )

                    # Add final result once after all retry attempts.
                    context.add_result(result)
                    results.append(result)

                    # Persist final execution status and retry details.
                    self.repository.complete_execution(
                        execution_id=child_id,
                        status=result.status,
                        metadata={
                            "output": result.output,
                            "retry_attempts": attempts,
                            "failure_reason": failure_reason,
                            "attempt_history": retry_result[
                                "attempt_history"
                            ],
                        },
                        error_code=(
                            "AGENT_EXECUTION_ERROR"
                            if result.status == "FAILED"
                            else None
                        ),
                        error_message=failure_reason,
                    )

                completed = sum(
                    r.status == "COMPLETED" for r in results
                )

                failed = sum(
                    r.status == "FAILED" for r in results
                )

                skipped = sum(
                    r.status == "SKIPPED" for r in results
                )

                # Determine overall workflow status.
                if completed == len(results):
                    status = ExecutionStatus.COMPLETED

                elif completed > 0:
                    status = ExecutionStatus.PARTIALLY_COMPLETED

                else:
                    status = ExecutionStatus.FAILED

                workflow_status_label = status.value

                workflow_error_code = (
                    "WORKFLOW_PARTIAL_FAILURE"
                    if failed or skipped
                    else None
                )

                # Complete parent execution log.
                self.repository.complete_execution(
                    execution_id=parent_id,
                    status=status.value,
                    metadata={
                        "executed_agents": [
                            {
                                "agent": r.agent_name.value,
                                "status": r.status,
                            }
                            for r in results
                        ],
                        "successful_count": completed,
                        "failed_count": failed,
                        "skipped_count": skipped,
                    },
                    error_code=workflow_error_code,
                )

                return OrchestrationResponse(
                    execution_id=parent_id,
                    status=status,
                    executed_agents=results,
                    final_response={
                        "agent_outputs": context.get_all_outputs(),
                        "message": (
                            "Workflow completed successfully"
                            if not failed and not skipped
                            else "Workflow completed with exceptions"
                        ),
                    },
                )

            except Exception as exc:

                logger.exception(
                    "Orchestration workflow failed",
                    extra={
                        "execution_id": str(parent_id),
                        "trace_id": active_trace_id,
                    },
                )

                self.repository.complete_execution(
                    execution_id=parent_id,
                    status="FAILED",
                    error_code="ORCHESTRATION_ERROR",
                    error_message=str(exc),
                )

                raise

            finally:
                record_agent_execution(
                    agent_name="orchestrator",
                    execution_type="ORCHESTRATION",
                    status=workflow_status_label,
                    duration_seconds=(
                        time.perf_counter() - workflow_started
                    ),
                    error_code=workflow_error_code,
                )
