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
import time

import pytest

from toolops import readonly, sideeffect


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
