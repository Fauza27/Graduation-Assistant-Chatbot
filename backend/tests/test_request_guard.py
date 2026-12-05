import asyncio
import time

import pytest

from src.monitoring.context import clear_current, get_current, new_collector
from src.monitoring.errors import RequestDeadlineExceeded
from src.services.request_guard import run_with_deadline


@pytest.mark.asyncio
async def test_returns_result_and_keeps_request_context_in_worker_thread():
    collector = new_collector("ctx-test", "test")
    try:
        assert await run_with_deadline(lambda: get_current() is collector, timeout=1) is True
        assert not collector._response_abandoned.is_set()
    finally:
        clear_current()


@pytest.mark.asyncio
async def test_timeout_raises_and_marks_response_abandoned():
    collector = new_collector("timeout-test", "test")
    try:
        started = time.perf_counter()
        with pytest.raises(RequestDeadlineExceeded):
            await run_with_deadline(lambda: time.sleep(0.3), timeout=0.05)
        assert time.perf_counter() - started < 0.25
        assert collector._response_abandoned.is_set()
        await asyncio.sleep(0.3)
    finally:
        clear_current()
