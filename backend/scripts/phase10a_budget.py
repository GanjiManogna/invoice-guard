"""Stop policy for the isolated Phase 10A verification harness."""

from collections.abc import Iterable

IMMEDIATE_STOP = frozenset({
    "quota_exhausted", "rate_limited", "authentication", "model_unavailable",
    "configuration", "invalid_request",
})


def should_stop(category: str | None, previous_failures: int) -> bool:
    """Stop on a hard failure or a second failure, even if separated by success."""
    return category in IMMEDIATE_STOP or bool(category and previous_failures >= 1)


def count_failures(categories: Iterable[str | None]) -> int:
    return sum(bool(category) for category in categories)
