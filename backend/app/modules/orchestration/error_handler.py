
import logging

from app.modules.orchestration.exceptions import AgentExecutionError

logger = logging.getLogger(__name__)


class AgentErrorHandler:

    RETRYABLE_EXCEPTIONS = (
        TimeoutError,
        ConnectionError,
    )

    def is_retryable(self, error: Exception) -> bool:
        if isinstance(error, AgentExecutionError):
            return error.retryable

        return isinstance(error, self.RETRYABLE_EXCEPTIONS)

    def get_failure_reason(self, error: Exception) -> str:
        if isinstance(error, TimeoutError):
            return "Agent execution timed out."

        if isinstance(error, ConnectionError):
            return "External service connection failed."

        return str(error) or error.__class__.__name__

    def log_failure(
        self,
        agent_name: str,
        attempt: int,
        error: Exception,
    ) -> None:
        logger.exception(
            "Agent execution failed",
            extra={
                "agent_name": agent_name,
                "retry_attempt": attempt,
                "failure_reason": self.get_failure_reason(error),
                "retryable": self.is_retryable(error),
            },
        )
