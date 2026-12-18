"""Regression tests for the offline verification stop policy."""

import pytest

from scripts.phase10a_budget import count_failures, should_stop


@pytest.mark.parametrize("category", [
    "quota_exhausted", "rate_limited", "authentication", "model_unavailable",
    "configuration", "invalid_request",
])
def test_hard_failure_stops_immediately(category):
    assert should_stop(category, 0)


def test_second_failure_stops_even_after_intervening_success():
    assert not should_stop("provider_unavailable", 0)
    assert not should_stop(None, 1)
    assert should_stop("network", 1)
    assert not should_stop(None, 0)
    assert count_failures(["provider_unavailable", None, None]) == 1
    assert should_stop("provider_unavailable", count_failures(["provider_unavailable", None, None]))
