
from app.modules.orchestration.registry import AgentRegistry
from app.modules.orchestration.executor import AgentExecutor
from app.modules.orchestration.service import AgentOrchestrator
from app.modules.orchestration.repository import OrchestrationRepository

_registry = AgentRegistry()


def register_agents(agent_adapters: dict) -> None:
    """
    Register existing agent service adapters during
    application startup.
    """
    from app.modules.orchestration.schema import AgentName

    for name, adapter in agent_adapters.items():
        _registry.register(AgentName(name), adapter)


def get_orchestrator(db_pool):
    repository = OrchestrationRepository(db_pool)
    executor = AgentExecutor(_registry)

    return AgentOrchestrator(
        registry=_registry,
        executor=executor,
        repository=repository,
    )
