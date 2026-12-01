import fakeredis
import pytest

from app.main import app
from app.rate_limit import RateLimiter, get_rate_limiter


@pytest.fixture(autouse=True)
def isolated_rate_limiter(monkeypatch):
    """Exercise real route/worker wiring without requiring a local Redis server."""
    limiter = RateLimiter(connection=fakeredis.FakeStrictRedis())
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    monkeypatch.setattr('app.queueing.get_rate_limiter', lambda: limiter)
    yield limiter
    app.dependency_overrides.pop(get_rate_limiter, None)


@pytest.fixture(autouse=True)
def offline_fulltext_plan(monkeypatch):
    monkeypatch.setenv('FULLTEXT_PLAN_NETWORK', 'false')
    yield


@pytest.fixture(autouse=True)
def disable_task_lease_by_default(monkeypatch):
    # Stage enqueueing in tests has no polling client; lease behavior is covered
    # explicitly in test_task_lease.py.
    monkeypatch.setenv('TASK_LEASE_ENABLED', 'false')
    yield
