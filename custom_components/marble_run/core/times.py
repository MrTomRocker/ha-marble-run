"""The times that a stopwatch has measured."""

from dataclasses import asdict, dataclass, field
from typing import Any

# How many of the latest times are kept. The record and the average are about all.
MAX_LATEST = 10


@dataclass(slots=True)
class Times:
    """What is left of all measured times, in seconds."""

    count: int = 0
    total: float = 0.0
    best: float | None = None
    # The newest one first.
    latest: list[float] = field(default_factory=list)

    def add(self, seconds: float) -> bool:
        """Add a time. Returns whether it is a record, which the first one always is."""
        self.count += 1
        self.total += seconds
        self.latest = [seconds, *self.latest][:MAX_LATEST]
        if self.best is not None and seconds >= self.best:
            return False
        self.best = seconds
        return True

    def as_dict(self) -> dict[str, Any]:
        """Return the times for storage and for the page."""
        return asdict(self)
