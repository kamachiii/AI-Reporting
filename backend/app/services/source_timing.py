"""Request-local, additive source timing. No SQL, credentials or permission cache."""
from contextlib import contextmanager
from contextvars import ContextVar
import time

_timing = ContextVar('source_stage_timing', default=None)
FIELDS = {'sql_permission_ms', 'sql_data_ms', 'sql_pool_acquire_ms',
          'sql_cleanup_ms', 'sql_worker_queue_ms', 'sql_worker_ms'}


@contextmanager
def source_timing(timing):
    token = _timing.set(timing)
    try:
        yield
    finally:
        _timing.reset(token)


def record_source_time(name, milliseconds):
    timing = _timing.get()
    if timing is not None and name in FIELDS:
        timing[name] = timing.get(name, 0.0) + max(0.0, milliseconds)


@contextmanager
def source_stage(name):
    start = time.perf_counter()
    try:
        yield
    finally:
        record_source_time(name, (time.perf_counter() - start) * 1000)
