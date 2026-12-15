import asyncio
import inspect
import logging
from typing import Any,Awaitable,Callable

from app.modules.orchestration.context import ExecutionContext
from app.modules.orchestration.registry import AgentRegistry

from app.modules.orchestration.schema import (
    AgentName,
    AgentResult,
)
from app.modules.orchestration.retry_policy import RetryPolicy
from app.modules.orchestration.error_handler import AgentErrorHandler
from app.modules.orchestration.exceptions import (
    AgentExecutionFailed,
    AgentExecutionTimeout,
)
logger = logging.getLogger(__name__)


class AgentExecutor:

    def __init__(
    self,
    registry: AgentRegistry,
    retry_policy: RetryPolicy | None = None,
    error_handler: AgentErrorHandler | None = None,
    ):
        self.registry = registry
        self.retry_policy = retry_policy or RetryPolicy()
        self.error_handler = error_handler or AgentErrorHandler()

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
        
    
    async def execute_with_retry(
        self,
        agent_name: str,
        operation: Callable[[], Awaitable[Any]],
    ) -> dict[str, Any]:

        max_attempts = self.retry_policy.max_attempts
        attempt_history = []

        for attempt in range(1, max_attempts + 1):

            try:
                logger.info(
                    "Starting agent execution",
                    extra={
                        "agent_name": agent_name,
                        "attempt": attempt,
                    },
                )

                result = await asyncio.wait_for(
                    operation(),
                    timeout=self.retry_policy.timeout_seconds,
                )

                attempt_history.append({
                    "attempt": attempt,
                    "status": "COMPLETED",
                    "failure_reason": None,
                })

                return {
                    "agent_name": agent_name,
                    "status": "COMPLETED",
                    "attempts": attempt,
                    "result": result,
                    "failure_reason": None,
                    "attempt_history": attempt_history,
                }

            except asyncio.CancelledError:
                raise

            except TimeoutError:
                execution_error = AgentExecutionTimeout(agent_name)

            except Exception as exc:
                execution_error = exc

            # Record the failure outside the except block.
            failure_reason = (
                self.error_handler.get_failure_reason(
                    execution_error
                )
            )

            self.error_handler.log_failure(
                agent_name=agent_name,
                attempt=attempt,
                error=execution_error,
            )

            attempt_history.append({
                "attempt": attempt,
                "status": "FAILED",
                "failure_reason": failure_reason,
            })

            should_retry = (
                attempt < max_attempts
                and self.error_handler.is_retryable(
                    execution_error
                )
            )

            if not should_retry:

                return {
                    "agent_name": agent_name,
                    "status": "FAILED",
                    "attempts": attempt,
                    "result": None,
                    "failure_reason": failure_reason,
                    "attempt_history": attempt_history,
                }

            delay = self.retry_policy.get_delay(attempt)

            logger.warning(
                "Retrying agent execution",
                extra={
                    "agent_name": agent_name,
                    "attempt": attempt,
                    "next_attempt": attempt + 1,
                    "retry_delay": delay,
                },
            )

            await asyncio.sleep(delay)

        raise AgentExecutionFailed(
            message="Agent execution exhausted all attempts.",
            agent_name=agent_name,
        )
