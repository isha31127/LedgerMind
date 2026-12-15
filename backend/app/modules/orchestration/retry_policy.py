from dataclasses import dataclass
from typing import Type


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    initial_delay: float = 1.0
    backoff_multiplier: float = 2.0
    max_delay: float = 10.0
    timeout_seconds: float = 60.0

    def __post_init__(self):
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")

        if self.initial_delay < 0:
            raise ValueError("initial_delay cannot be negative")

        if self.backoff_multiplier < 1:
            raise ValueError("backoff_multiplier must be at least 1")

        if self.max_delay < 0:
            raise ValueError("max_delay cannot be negative")

        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")

    def get_delay(self, attempt: int) -> float:
        delay = self.initial_delay * (
            self.backoff_multiplier ** (attempt - 1)
        )
        return min(delay, self.max_delay)
