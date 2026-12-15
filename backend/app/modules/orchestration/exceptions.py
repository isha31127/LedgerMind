
class AgentExecutionError(Exception):
    """Base exception for agent execution failures."""

    def __init__(
        self,
        message: str,
        agent_name: str | None = None,
        retryable: bool = False,
    ):
        self.message = message
        self.agent_name = agent_name
        self.retryable = retryable

        super().__init__(message)


class AgentExecutionTimeout(AgentExecutionError):
    """Raised when an agent exceeds its execution timeout."""

    def __init__(self, agent_name: str | None = None):
        super().__init__(
            message="Agent execution timed out.",
            agent_name=agent_name,
            retryable=True,
        )


class AgentExecutionFailed(AgentExecutionError):
    """Raised when an agent exhausts its execution attempts."""

    pass


class AgentNotFoundError(AgentExecutionError):
    """Raised when the requested agent is not registered."""

    def __init__(self, agent_name: str):
        super().__init__(
            message=f"Agent '{agent_name}' is not registered.",
            agent_name=agent_name,
            retryable=False,
        )
