"""Transient pooler/TLS failures must reconnect instead of stranding work."""

import pytest
from sqlalchemy.exc import OperationalError

from app import db as db_module


def _ssl_eof_error():
    return OperationalError(
        'SELECT 1',
        {},
        Exception('consuming input failed: SSL error: unexpected eof while reading'),
    )


class _Session:
    def __init__(self, rollback_calls=None):
        self.rollback_calls = rollback_calls

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def rollback(self):
        if self.rollback_calls is not None:
            self.rollback_calls.append(1)


def test_transient_db_error_matches_pooler_tls_disconnect():
    assert db_module.is_transient_db_error(_ssl_eof_error()) is True
    assert db_module.is_transient_db_error(RuntimeError('ssl error')) is False
    assert db_module.is_transient_db_error(
        OperationalError('SELECT 1', {}, Exception('no such table'))
    ) is False


def test_retry_session_operation_uses_a_fresh_session(monkeypatch):
    calls = {'sessions': 0, 'operations': 0}
    monkeypatch.setattr(db_module, 'dispose_engine', lambda: None)
    monkeypatch.setattr(db_module, 'retry_db_pause', lambda attempt: None)

    def factory():
        calls['sessions'] += 1
        return _Session()

    def operation(session):
        calls['operations'] += 1
        if calls['operations'] == 1:
            raise _ssl_eof_error()
        return 'ok'

    assert db_module.retry_session_operation(factory, operation) == 'ok'
    assert calls == {'sessions': 2, 'operations': 2}


def test_retry_session_operation_does_not_retry_non_transient_errors(monkeypatch):
    monkeypatch.setattr(db_module, 'dispose_engine', lambda: None)
    monkeypatch.setattr(db_module, 'retry_db_pause', lambda attempt: None)
    calls = []

    def factory():
        calls.append(1)
        return _Session()

    def operation(session):
        raise RuntimeError('bad request')

    with pytest.raises(RuntimeError):
        db_module.retry_session_operation(factory, operation)
    assert len(calls) == 1


def test_retry_db_operation_rolls_back_and_repeats(monkeypatch):
    rollbacks = []
    session = _Session(rollbacks)
    monkeypatch.setattr(db_module, 'dispose_engine', lambda: None)
    monkeypatch.setattr(db_module, 'retry_db_pause', lambda attempt: None)
    calls = {'n': 0}

    def operation():
        calls['n'] += 1
        if calls['n'] == 1:
            raise _ssl_eof_error()
        return 'ok'

    assert db_module.retry_db_operation(session, operation) == 'ok'
    assert calls['n'] == 2
    assert rollbacks == [1]


def test_initialize_database_reconnects_on_transient_failure(monkeypatch):
    calls = []
    monkeypatch.setattr(db_module, 'dispose_engine', lambda: None)
    monkeypatch.setattr(db_module, 'retry_db_pause', lambda attempt: None)

    def flaky(bind):
        calls.append(bind)
        if len(calls) == 1:
            raise _ssl_eof_error()

    monkeypatch.setattr(db_module, '_initialize_database', flaky)
    db_module.initialize_database('bind')
    assert calls == ['bind', 'bind']
