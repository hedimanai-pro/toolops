"""
Name: coalescer.py

Description: Request coalescing for concurrent tool calls.

Last_updated: 2026-12-22

Updated_by: Hedi Manai
Github: https://github.com/hedimanai-pro
LinkedIn: https://www.linkedin.com/in/hedimanai

Note: This project is open source for knowledge sharing
"""

from __future__ import annotations

import asyncio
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

        self._pending: dict[str, _PendingCall] = {}

    async def execute(self, key: str, func: Callable[..., Any], **kwargs: Any) -> Any:
        """
        Execute function or wait for a pending execution of the same key.

        The execution belongs to no caller in particular: it is cancelled only
        when every caller is.

        Args:
            key: Coalescing key.
            func: Function to execute.
            kwargs: Arguments for the function.

        Returns:
            Result of the execution.
        """

        pending = self._pending.get(key)
        if pending is None:
            pending = _PendingCall(asyncio.ensure_future(func(**kwargs)))
            self._pending[key] = pending

        pending.waiters += 1
        try:
            return await asyncio.shield(pending.task)

        finally:
            pending.waiters -= 1
            if not pending.waiters:
                pending.task.cancel()

            finished = pending.task.done() or not pending.waiters
            if finished and self._pending.get(key) is pending:
                del self._pending[key]
