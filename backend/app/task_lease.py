"""Client lease: the task continues only while its client keeps polling.

Each task read/answer refreshes a short Redis TTL. Before enqueuing a stage the
queue checks the lease; when it has expired the client is gone, so the task is
marked failed instead of occupying a worker slot for an absent reader.
"""
import os

from redis import Redis

from app.config import get_settings

LEASE_PREFIX = 'task-lease:'


def lease_enabled():
    return os.environ.get('TASK_LEASE_ENABLED', 'true').strip().lower() not in {
        '0', 'false', 'no', 'off',
    }


def lease_seconds():
    try:
        minutes = float(os.environ.get('TASK_LEASE_MINUTES', '15'))
    except (TypeError, ValueError):
        minutes = 15.0
    return max(60, int(minutes * 60))


def _connection():
    url = get_settings().redis_url
    if not url:
        return None
    return Redis.from_url(url, socket_connect_timeout=1.0, socket_timeout=1.0)


def touch_task_lease(task_id, connection=None):
    if not lease_enabled():
        return
    conn = connection
    try:
        conn = conn or _connection()
        if conn is None:
            return
        conn.set(LEASE_PREFIX + str(task_id), '1', ex=lease_seconds())
    except Exception:
        # Lease refresh is advisory; never fail a request because Redis hiccuped.
        return


def lease_alive(task_id, connection=None):
    if not lease_enabled():
        return True
    try:
        conn = connection or _connection()
        if conn is None:
            return True
        return bool(conn.exists(LEASE_PREFIX + str(task_id)))
    except Exception:
        # Fail open: a Redis outage must not freeze legitimate tasks.
        return True