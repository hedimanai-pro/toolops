"""
Name: test_sync_wrapper.py

Description: Tests for synchronous execution wrappers.

Last_updated: 2026-05-16

Updated_by: Hedi Manai
Github: https://github.com/hedimanai-pro
LinkedIn: https://www.linkedin.com/in/hedimanai

Note: This project is open source for knowledge sharing
"""

import asyncio
import subprocess
import sys
import threading
import time
from unittest.mock import AsyncMock, MagicMock

import pytest

from toolops import cache_manager, readonly, sideeffect, tool
from toolops.cache import MemoryCache, ValkeyCache


@readonly(cache_backend=None)
def sync_tool_wrapped(x: int) -> int:
    """
    A sample synchronous tool for testing wrappers.

    Args:
        x: Input integer.

    Returns:
        Double the input.
    """

    return x * 2


def test_sync_wrapper_no_loop():
    """Test sync-wrapped tool execution without an active event loop."""

    result = sync_tool_wrapped(10)
    assert result == 20


@pytest.mark.asyncio
async def test_f001_ac7_sync_tool_runs_inside_active_loop():
    """F-001.AC7: a sync tool returns its result while a loop is running."""

    assert sync_tool_wrapped(10) == 20


def test_f001_ac8_sync_tool_honours_timeout():
    """F-001.AC8: a sync tool exceeding its timeout raises without waiting."""

    @sideeffect(timeout=0.05)
    def slow() -> str:
        time.sleep(1.0)
        return "finished"

    start = time.monotonic()
    with pytest.raises(asyncio.TimeoutError):
        slow()
    assert time.monotonic() - start < 0.8


def test_f001_ac8_sync_tool_with_timeout_keeps_result_and_error():
    """F-001.AC8: results and errors still pass through within the timeout."""

    @sideeffect(timeout=5.0)
    def divide(a: int, b: int) -> float:
        return a / b

    assert divide(4, 2) == 2.0
    with pytest.raises(ZeroDivisionError):
        divide(1, 0)


def test_sync_call_works():
    """Test inline sync tool definition and execution."""

    @readonly(cache_backend=None)
    def add_sync(a: int, b: int) -> int:
        return a + b

    assert add_sync(5, 5) == 10


def _loop_bound_client(store: dict[str, str]) -> AsyncMock:
    """
    Build a Valkey client that only works on the loop that opened it.

    Args:
        store: Dictionary receiving the written values.

    Returns:
        Client double, as strict as a real connection.
    """

    client = AsyncMock()
    owner: list[asyncio.AbstractEventLoop] = []

    def check_loop() -> None:
        owner.append(asyncio.get_running_loop())
        if owner[0] is not owner[-1]:
            raise RuntimeError("Event loop is closed")

    async def get(key: str):
        check_loop()
        return store.get(key)

    async def write(key: str, value: str, **_options):
        check_loop()
        store[key] = value

    client.get.side_effect = get
    client.set.side_effect = write
    client.scan.return_value = (0, [])
    return client


def test_f003_ac5_sync_tools_reuse_a_network_cache(monkeypatch, caplog):
    """F-003.AC5: consecutive sync calls share one network connection."""
    client = _loop_bound_client({})
    monkeypatch.setattr("redis.asyncio.Redis", MagicMock(return_value=client))
    cache_manager.register("valkey", ValkeyCache())
    calls = []

    @readonly(cache_backend="valkey")
    def lookup(x):
        calls.append(x)
        return x

    assert [lookup(1), lookup(1), lookup(1)] == [1, 1, 1]
    assert calls == [1]

    async def from_a_running_loop():
        return lookup(1)

    assert asyncio.run(from_a_running_loop()) == 1
    assert calls == [1]
    assert "error" not in caplog.text


def _run_threads(function, count: int = 8) -> list:
    """
    Call a function from several threads at once.

    Args:
        function: Function receiving the thread number.
        count: Number of threads.

    Returns:
        Results and exceptions, in completion order.
    """

    outcomes = []
    barrier = threading.Barrier(count)

    def run(number: int) -> None:
        barrier.wait()
        try:
            outcomes.append(function(number))
        except Exception as exc:
            outcomes.append(exc)

    threads = [
        threading.Thread(target=run, args=(number,), daemon=True)
        for number in range(count)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(15)
    return outcomes


def test_f003_ac6_sync_calls_coalesce_across_threads():
    """F-003.AC6: concurrent threads all get the result of one execution."""
    calls = []

    @tool(coalesce=True)
    def slow(x):
        calls.append(x)
        time.sleep(0.5)
        return x

    assert _run_threads(lambda _: slow(1)) == [1] * 8
    assert calls == [1]

    @tool(coalesce=True)
    def broken():
        time.sleep(0.5)
        raise ValueError("down")

    outcomes = _run_threads(lambda _: broken())
    assert [str(outcome) for outcome in outcomes] == ["down"] * 8


def test_f003_ac6_async_calls_coalesce_from_several_loops():
    """F-003.AC6: loops running in different threads do not disturb each other."""

    @tool(coalesce=True)
    async def slow(x):
        await asyncio.sleep(0.2)
        return x

    assert _run_threads(lambda _: asyncio.run(slow(1))) == [1] * 8


def test_f003_ac7_memory_cache_is_thread_safe(caplog):
    """F-003.AC7: threads can share a memory cache."""
    cache_manager.register("memory", MemoryCache())

    @readonly()
    def table(size):
        return [list(range(50)) for _ in range(200)]

    outcomes = _run_threads(lambda _: [len(table(i % 5)) for i in range(40)])

    assert outcomes == [[200] * 40] * 8
    assert "cache_read_error" not in caplog.text
    assert "cache_write_error" not in caplog.text


def test_f003_ac8_open_sqlite_cache_does_not_block_exit(tmp_path):
    """F-003.AC8: a program that never closes SQLiteCache still ends."""
    script = """
from toolops import cache_manager, readonly
from toolops.cache import SQLiteCache

cache_manager.register("db", SQLiteCache("cache.db"))

@readonly(cache_backend="db")
def lookup(x):
    return x

print(lookup(1), lookup(1))
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines()[-1] == "1 1"
