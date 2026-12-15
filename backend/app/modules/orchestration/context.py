
from typing import Any
from uuid import UUID, uuid4

from app.modules.orchestration.schema import (
    AgentName,
    AgentResult,
)


class ExecutionContext:

    def __init__(
        self,
        user_id: UUID,
        message: str,
        input_data: dict[str, Any] | None = None,
    ):
        self.execution_id = uuid4()
        self.user_id = user_id
        self.message = message

        self.input_data = input_data or {}

        self.agent_outputs: dict[str, dict[str, Any]] = {}

        self.agent_results: list[AgentResult] = []

        self.metadata: dict[str, Any] = {}

    def add_result(self, result: AgentResult) -> None:
        self.agent_results.append(result)

        if result.status == "COMPLETED":
            self.agent_outputs[result.agent_name.value] = (
                result.output
            )

    def get_output(
        self,
        agent_name: AgentName,
    ) -> dict[str, Any] | None:

        return self.agent_outputs.get(agent_name.value)

    def get_all_outputs(self) -> dict[str, dict[str, Any]]:
        return self.agent_outputs.copy()

    def to_dict(self) -> dict[str, Any]:
        return {
            "execution_id": str(self.execution_id),
            "user_id": str(self.user_id),
            "message": self.message,
            "input_data": self.input_data,
            "agent_outputs": self.agent_outputs,
            "metadata": self.metadata,
        }
