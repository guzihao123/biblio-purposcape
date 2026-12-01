import multiprocessing
import os
import signal
import sys
import time
from pathlib import Path

from redis import Redis


sys.path.insert(0, str(Path(__file__).resolve().parent / 'backend'))

from app.queueing import QUEUE_NAME, ProtectedWorker
from app.orchestration import register_stage_services
from app.recovery import start_recovery_scheduler

MAX_CONCURRENCY = 4


def worker_count():
    try:
        value = int(os.environ.get('WORKER_CONCURRENCY', '1'))
    except (TypeError, ValueError):
        value = 1
    return max(1, min(value, MAX_CONCURRENCY))


def run_worker(redis_url):
    connection = Redis.from_url(redis_url)
    register_stage_services()
    ProtectedWorker([QUEUE_NAME], connection=connection).work()


def ensure_children(children, redis_url, concurrency, process_factory=None):
    """Spawn missing workers and restart exited ones; returns restarted slots."""
    process_factory = process_factory or multiprocessing.Process
    restarted = []
    for slot in range(concurrency):
        child = children.get(slot)
        if child is not None and child.is_alive():
            continue
        if child is not None:
            restarted.append(slot)
            print(
                f'[worker] slot {slot} exited with code {child.exitcode}; restarting',
                file=sys.stderr,
                flush=True,
            )
        process = process_factory(
            target=run_worker,
            args=(redis_url,),
            name=f'rq-worker-{slot}',
        )
        process.start()
        children[slot] = process
    return restarted


def supervise(redis_url, concurrency, interval_seconds=5.0, process_factory=None):
    children = {}
    stopping = False

    def stop(signum, frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    while not stopping:
        ensure_children(children, redis_url, concurrency, process_factory)
        time.sleep(interval_seconds)
    for child in children.values():
        child.terminate()
    for child in children.values():
        child.join(timeout=15)


def main():
    redis_url = os.environ.get('REDIS_URL')
    if not redis_url:
        raise RuntimeError('REDIS_URL is required')
    concurrency = worker_count()
    # The recovery sweeper must run exactly once per container, never per child.
    start_recovery_scheduler()
    if concurrency == 1:
        run_worker(redis_url)
        return
    print(f'[worker] supervising {concurrency} RQ processes on queue {QUEUE_NAME}', flush=True)
    supervise(redis_url, concurrency)


if __name__ == '__main__':
    main()