import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import worker  # noqa: E402


class FakeProcess:
    def __init__(self, target=None, args=(), name=None):
        self.target = target
        self.args = args
        self.name = name
        self.started = False
        self.alive = False
        self.exitcode = None
        self.terminated = False

    def start(self):
        self.started = True
        self.alive = True
        self.exitcode = None

    def is_alive(self):
        return self.alive

    def terminate(self):
        self.terminated = True
        self.alive = False

    def join(self, timeout=None):
        return None


def test_worker_count_defaults_and_bounds(monkeypatch):
    monkeypatch.delenv('WORKER_CONCURRENCY', raising=False)
    assert worker.worker_count() == 1
    monkeypatch.setenv('WORKER_CONCURRENCY', '2')
    assert worker.worker_count() == 2
    monkeypatch.setenv('WORKER_CONCURRENCY', '0')
    assert worker.worker_count() == 1
    monkeypatch.setenv('WORKER_CONCURRENCY', '99')
    assert worker.worker_count() == worker.MAX_CONCURRENCY
    monkeypatch.setenv('WORKER_CONCURRENCY', 'abc')
    assert worker.worker_count() == 1


def test_ensure_children_spawns_all_slots():
    created = []

    def factory(**kwargs):
        process = FakeProcess(**kwargs)
        created.append(process)
        return process

    children = {}
    worker.ensure_children(children, 'redis://example', 2, process_factory=factory)

    assert len(children) == 2
    assert {process.name for process in children.values()} == {'rq-worker-0', 'rq-worker-1'}
    assert all(process.started and process.alive for process in children.values())


def test_ensure_children_restarts_exited_slot_only():
    created = []

    def factory(**kwargs):
        process = FakeProcess(**kwargs)
        created.append(process)
        return process

    children = {}
    worker.ensure_children(children, 'redis://example', 2, process_factory=factory)
    children[0].alive = False
    children[0].exitcode = 1

    restarted = worker.ensure_children(children, 'redis://example', 2, process_factory=factory)

    assert restarted == [0]
    assert children[0].alive is True
    assert children[1] is created[1]
    assert [process.name for process in created].count('rq-worker-0') == 2