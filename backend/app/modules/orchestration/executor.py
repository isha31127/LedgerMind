
import inspect
import logging
from typing import Any

from app.modules.orchestration.context import ExecutionContext
from app.modules.orchestration.registry import AgentRegistry
from app.modules.orchestration.schema import (
    AgentName,
    AgentResult,
)

logger = logging.getLogger(__name__)


class AgentExecutor:

    def __init__(self, registry: AgentRegistry):
        self.registry = registry

    async def execute(
        self,
        agent_name: AgentName,
        context: ExecutionContext,
    ) -> AgentResult:

        try:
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
