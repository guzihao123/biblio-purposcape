import fakeredis
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Base, InviteSession, Task, TaskEvent, TaskJob, TaskProgress
from app.queueing import CLIENT_LEFT_MESSAGE, QueueAdapter
from app.task_lease import lease_alive, touch_task_lease


@pytest.fixture
def session_factory():
    engine = create_engine(
        'sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    with factory() as db:
        db.add(InviteSession(id='lease-owner'))
        db.add(Task(id='lease-task', session_id='lease-owner', state='generating'))
        db.add(TaskProgress(task_id='lease-task', stage='generate', message='', percent=0))
        db.commit()
    return factory


class RecordingQueue:
    def __init__(self):
        self.calls = []

    def enqueue(self, func, *args, **kwargs):
        self.calls.append((func, args, kwargs))
        return 'job-1'


def test_touch_and_lease_alive_roundtrip(monkeypatch):
    monkeypatch.delenv('TASK_LEASE_ENABLED', raising=False)
    client = fakeredis.FakeStrictRedis()

    assert lease_alive('t1', connection=client) is False
    touch_task_lease('t1', connection=client)
    assert lease_alive('t1', connection=client) is True


def test_lease_disabled_always_alive(monkeypatch):
    monkeypatch.setenv('TASK_LEASE_ENABLED', 'false')
    client = fakeredis.FakeStrictRedis()
    assert lease_alive('t1', connection=client) is True


def test_lease_fails_open_when_redis_errors():
    class BrokenConnection:
        def exists(self, key):
            raise ConnectionError('redis down')

    assert lease_alive('t1', connection=BrokenConnection()) is True


def test_enqueue_without_lease_marks_client_left(session_factory, monkeypatch):
    monkeypatch.delenv('TASK_LEASE_ENABLED', raising=False)
    redis = fakeredis.FakeStrictRedis()
    queue = RecordingQueue()
    adapter = QueueAdapter(queue=queue, connection=redis, session_factory=session_factory)

    result = adapter.enqueue_stage('lease-task', 'generate')

    assert result is None
    assert queue.calls == []
    with session_factory() as db:
        task = db.get(Task, 'lease-task')
        progress = db.get(TaskProgress, 'lease-task')
        assert task.state == 'error'
        assert progress.message == CLIENT_LEFT_MESSAGE
        events = db.query(TaskEvent).filter_by(task_id='lease-task').all()
        assert any(event.event_type == 'client_lease_expired' for event in events)


def test_enqueue_with_lease_queues_stage(session_factory, monkeypatch):
    monkeypatch.delenv('TASK_LEASE_ENABLED', raising=False)
    redis = fakeredis.FakeStrictRedis()
    touch_task_lease('lease-task', connection=redis)
    queue = RecordingQueue()
    adapter = QueueAdapter(queue=queue, connection=redis, session_factory=session_factory)

    result = adapter.enqueue_stage('lease-task', 'generate')

    assert result == 'job-1'
    assert len(queue.calls) == 1
    with session_factory() as db:
        assert db.get(Task, 'lease-task').state != 'error'

def test_watchdog_stops_when_lease_expires():
    import threading
    import time as time_module

    from app.stage_watchdog import StageWatchdog

    exits = []
    lost = threading.Event()
    watchdog = StageWatchdog(
        'generate',
        'task-1',
        heartbeat_seconds=0.02,
        hard_timeout_seconds=5.0,
        exit_fn=exits.append,
        lease_check=lambda: False,
        on_lease_lost=lost.set,
    )

    with watchdog:
        deadline = time_module.monotonic() + 2.0
        while not exits and time_module.monotonic() < deadline:
            time_module.sleep(0.02)

    assert exits == [1]
    assert lost.wait(1.0)
