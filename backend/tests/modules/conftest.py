from dataclasses import dataclass, field
from typing import Any


@dataclass
class RecordedQuery:
    """Captures an executed SQL query and its bound parameters."""

    query: Any
    params: tuple[Any, ...]


class FakeCursor:
    """In-memory mock for a Psycopg cursor."""

    def __init__(self, conn: "FakeConnection") -> None:
        self._conn = conn

    def __enter__(self) -> "FakeCursor":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        return None

    def execute(self, query: Any, params: tuple[Any, ...] = ()) -> None:
        self._conn.executed.append(RecordedQuery(query=query, params=tuple(params)))
        if self._conn.side_effects:
            next_effect = self._conn.side_effects.pop(0)
            if isinstance(next_effect, Exception):
                raise next_effect
            self._conn._current_effect = next_effect
        else:
            self._conn._current_effect = None

    @property
    def rowcount(self) -> int:
        effect = self._conn._current_effect
        if isinstance(effect, int):
            return effect
        return 1

    def fetchone(self) -> dict[str, Any] | None:
        effect = self._conn._current_effect
        if callable(effect):
            return effect()
        return effect

    def fetchall(self) -> list[dict[str, Any]]:
        effect = self._conn._current_effect
        if effect is None:
            return []
        return list(effect)


@dataclass
class FakeConnection:
    """In-memory mock for a Psycopg Connection tracking commits and rollbacks."""

    side_effects: list[Any] = field(default_factory=list)
    executed: list[RecordedQuery] = field(default_factory=list)
    committed: int = 0
    rolled_back: int = 0
    _current_effect: Any = None

    def cursor(self, row_factory: Any = None) -> FakeCursor:
        return FakeCursor(self)

    def commit(self) -> None:
        self.committed += 1

    def rollback(self) -> None:
        self.rolled_back += 1
