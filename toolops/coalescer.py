"""
Name: coalescer.py

Description: Request coalescing for concurrent tool calls.

Last_updated: 2026-12-23

Updated_by: Hedi Manai
Github: https://github.com/hedimanai-pro
LinkedIn: https://www.linkedin.com/in/hedimanai

Note: This project is open source for knowledge sharing
"""

from __future__ import annotations

import asyncio
import threading
from concurrent.futures import Future
from dataclasses import dataclass
from typing import Any, Callable


@dataclass
class _PendingCall:
    """Execution in progress and number of callers waiting for it."""

    task: asyncio.Future[Any]
    waiters: int = 0


class RequestCoalescer:
    """Collapses concurrent calls with the same key into a single execution."""

    def __init__(self) -> None:
        """Initialize the pending requests store."""

        # A task can only be awaited from its own loop
        self._pending: dict[tuple[asyncio.AbstractEventLoop, str], _PendingCall] = {}
        self._blocking: dict[str, Future[Any]] = {}
        self._blocking_lock = threading.Lock()

    async def execute(self, key: str, func: Callable[..., Any], **kwargs: Any) -> Any:
        """
        Execute function or wait for a pending execution of the same key.

        The execution belongs to no caller in particular: it is cancelled only
        when every caller is. Calls are merged within an event loop.

        Args:
            key: Coalescing key.
            func: Function to execute.
            kwargs: Arguments for the function.

        Returns:
            Result of the execution.
        """

        call_id = (asyncio.get_running_loop(), key)
        pending = self._pending.get(call_id)
        if pending is None:
            pending = _PendingCall(asyncio.ensure_future(func(**kwargs)))
            self._pending[call_id] = pending

        pending.waiters += 1
        try:
            return await asyncio.shield(pending.task)

        finally:
            pending.waiters -= 1
            if not pending.waiters:
                pending.task.cancel()

            finished = pending.task.done() or not pending.waiters
            if finished and self._pending.get(call_id) is pending:
                del self._pending[call_id]

    async def execute_blocking(self, key: str, func: Callable[..., Any]) -> Any:
        """
        Execute function or wait for another thread executing the same key.

        Meant for synchronous tools, whose calls each own a thread and a loop.

        Args:
            key: Coalescing key.
            func: Function to execute.

        Returns:
            Result of the execution.
        """

        with self._blocking_lock:
            future = self._blocking.get(key)
            is_leader = future is None
            if future is None:
                future = self._blocking[key] = Future()

        if not is_leader:
            return await asyncio.shield(asyncio.wrap_future(future))

        try:
            result = await func()

        except BaseException as exc:
            self._release(key)
            # An interruption concerns the leader thread only
            failure = RuntimeError("The coalesced call was interrupted.")
            future.set_exception(exc if isinstance(exc, Exception) else failure)
            raise

        self._release(key)
        future.set_result(result)
        return result

    def _release(self, key: str) -> None:
        """
        Forget a finished execution.

        Args:
            key: Coalescing key.
        """

        with self._blocking_lock:
            del self._blocking[key]
