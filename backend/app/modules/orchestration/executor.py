
import inspect
import logging
import time
from typing import Any

from app.modules.orchestration.context import ExecutionContext
from app.modules.orchestration.registry import AgentRegistry
from app.modules.orchestration.schema import (
    AgentName,
    AgentResult,
)
from app.observability.metrics import (
    agent_execution_in_progress,
    record_agent_execution,
)
from app.observability.tracing import start_span

logger = logging.getLogger(__name__)


class AgentExecutor:

    def __init__(self, registry: AgentRegistry):
        self.registry = registry

    async def execute(
        self,
        agent_name: AgentName,
        context: ExecutionContext,
    ) -> AgentResult:
        started = time.perf_counter()
        status_label = "FAILED"
        error_code: str | None = "AGENT_EXECUTION_ERROR"
        agent_execution_in_progress.inc(agent_name=agent_name.value)

        try:
            with start_span(
                f"agent.{agent_name.value}",
                component="orchestration",
                attributes={
                    "agent.name": agent_name.value,
                    "execution.type": "AGENT",
                },
            ):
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

                agent_result = AgentResult(
                    agent_name=agent_name,
                    status="COMPLETED",
                    output=result,
                )
                status_label = "COMPLETED"
                error_code = None

                context.add_result(agent_result)

                return agent_result

        except Exception as exc:

            logger.exception(
                "Agent execution failed: %s",
                agent_name.value,
            )

            agent_result = AgentResult(
                agent_name=agent_name,
                status="FAILED",
                error=str(exc),
            )

            context.add_result(agent_result)

            return agent_result

        finally:
            agent_execution_in_progress.dec(agent_name=agent_name.value)
            record_agent_execution(
                agent_name=agent_name.value,
                execution_type="AGENT",
                status=status_label,
                duration_seconds=time.perf_counter() - started,
                error_code=error_code,
            )
