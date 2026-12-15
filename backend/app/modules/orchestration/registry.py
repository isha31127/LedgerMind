
from typing import Any, Protocol

from app.modules.orchestration.schema import AgentName


class AgentProtocol(Protocol):

    async def execute(
        self,
        message: str,
        input_data: dict[str, Any],
        context: dict[str, Any],
    ) -> dict[str, Any]:
        ...


class AgentRegistry:

    def __init__(self):
        self._agents: dict[AgentName, AgentProtocol] = {}

    def register(
        self,
        name: AgentName,
        agent: AgentProtocol,
    ) -> None:

        self._agents[name] = agent

    def get(self, name: AgentName) -> AgentProtocol:

        agent = self._agents.get(name)

        if agent is None:
            raise ValueError(
                f"Agent not registered: {name.value}"
            )

        return agent

    def get_registered_agents(self) -> list[AgentName]:
        return list(self._agents.keys())

    def is_registered(self, name: AgentName) -> bool:
        return name in self._agents
