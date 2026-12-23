"""
Name: middlewares.py

Description: Middleware pipeline architecture for ToolOps decorators.
              Extracts cross-cutting concerns (cache, retry, circuit breaker,
              coalescing, logging) from the monolithic @tool decorator into
              independent, testable, composable middlewares.

Last_updated: 2026-12-23

Updated_by: Hedi Manai
Github: https://github.com/hedimanai-pro
LinkedIn: https://www.linkedin.com/in/hedimanai

Note: This project is open source for knowledge sharing
"""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import inspect
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable

from toolops.cache import CacheEntry, cache_manager
from toolops.coalescer import RequestCoalescer
from toolops.logger import logger
from toolops.observability import metrics
from toolops.resilience import CircuitBreaker, CircuitOpenError


@dataclass
class ToolContext:
    """Mutable context shared across all middlewares in a single tool call."""

    # Static configuration (set once at decoration time)
    tool_name: str
    cache_backend: str | None
    cache_ttl: int
    stale_if_error: bool
    stale_ttl: int | None
    coalesce: bool
    timeout: float | None
    retry_count: int
    retry_delay: float
    fallback: Callable[..., Any] | Any | None
    circuit_breaker: bool
    tags: list[str]

    # Mutable state (evolves during pipeline execution)
    key: str = ""
    entry_tags: list[str] = field(default_factory=list)
    start: float = 0.0
    stale_entry: CacheEntry | None = None
    breaker: CircuitBreaker | None = None
    kwargs: dict[str, Any] = field(default_factory=dict)
    result_recorded: bool = False
    log_params: dict[str, Any] = field(default_factory=dict)  # already masked
    blocking: bool = False  # sync tool: each call owns its thread and loop


class Middleware(ABC):
    """Abstract base for all ToolOps middlewares."""

    @abstractmethod
    async def process(self, ctx: ToolContext, call_next: Callable[[], Any]) -> Any:
        """
        Process the middleware logic and delegate to the next layer.

        Args:
            ctx: Shared tool execution context.
            call_next: Function to call the next middleware (or the tool itself).

        Returns:
            The tool execution result (possibly modified by the middleware).
        """


class FallbackMiddleware(Middleware):
    """Fallback execution when all retries are exhausted.

    Positioned FIRST in the pipeline so it catches errors from
    all upstream middlewares (circuit breaker, retry exhausted, etc.).
    """

    async def process(self, ctx: ToolContext, call_next: Callable[[], Any]) -> Any:
        try:
            return await call_next()

        except Exception as exc:
            if ctx.fallback is None:
                raise

            result = await self._execute_fallback(ctx, exc)
            logger.warning("tool_fallback", tool=ctx.tool_name, reason=str(exc))
            metrics.record_tool_result(
                tool=ctx.tool_name,
                status="fallback",
                duration_s=time.monotonic() - ctx.start,
                cache=ctx.cache_backend,
                cached=False,
            )
            return result

    async def _execute_fallback(self, ctx: ToolContext, error: Exception) -> Any:
        fallback = ctx.fallback
        if not callable(fallback):
            return fallback

        signature = inspect.signature(fallback)
        call_kwargs: dict[str, Any] = {}
        accepts_var_kw = any(
            param.kind == inspect.Parameter.VAR_KEYWORD
            for param in signature.parameters.values()
        )

        if accepts_var_kw:
            call_kwargs.update(ctx.kwargs)
            call_kwargs["error"] = error
            call_kwargs["stale_value"] = (
                ctx.stale_entry.value if ctx.stale_entry else None
            )

        else:
            for name in signature.parameters:
                if name in ctx.kwargs:
                    call_kwargs[name] = ctx.kwargs[name]

                elif name == "error":
                    call_kwargs[name] = error

                elif name == "stale_value":
                    call_kwargs[name] = (
                        ctx.stale_entry.value if ctx.stale_entry else None
                    )

        result = fallback(**call_kwargs)
        if inspect.isawaitable(result):
            return await result
        return result


class LoggingMiddleware(Middleware):
    """Structured JSON logging for every tool call."""

    async def process(self, ctx: ToolContext, call_next: Callable[[], Any]) -> Any:
        ctx.start = time.monotonic()
        logger.info(
            "tool_start", tool=ctx.tool_name, tags=ctx.tags, params=ctx.log_params
        )
        metrics.record_tool_start(tool=ctx.tool_name, cache=ctx.cache_backend)

        try:
            result = await call_next()
            ms = (time.monotonic() - ctx.start) * 1000
            logger.info(
                "tool_success",
                tool=ctx.tool_name,
                duration_ms=round(ms, 2),
                cached=ctx.result_recorded,
            )
            # Record success metrics only if not already recorded by CacheMiddleware
            if not ctx.result_recorded:
                metrics.record_tool_result(
                    tool=ctx.tool_name,
                    status="success",
                    duration_s=time.monotonic() - ctx.start,
                    cache=ctx.cache_backend,
                    cached=False,
                )
            return result

        except Exception as exc:
            ms = (time.monotonic() - ctx.start) * 1000
            logger.error(
                "tool_failed",
                tool=ctx.tool_name,
                duration_ms=round(ms, 2),
                reason=str(exc),
            )
            # With a fallback, FallbackMiddleware records the final status
            if ctx.fallback is None:
                metrics.record_tool_result(
                    tool=ctx.tool_name,
                    status="failed",
                    duration_s=time.monotonic() - ctx.start,
                    cache=ctx.cache_backend,
                    cached=False,
                )
            raise


class CacheMiddleware(Middleware):
    """Cache lookup, stale-if-error fallback, and cache write."""

    async def process(self, ctx: ToolContext, call_next: Callable[[], Any]) -> Any:
        if not ctx.cache_backend:
            return await call_next()

        cache = ctx.cache_backend

        # --- Cache lookup ---
        try:
            cached = await cache_manager.get(cache, ctx.key)
            if cached is not None:
                self._record_hit(ctx, "fresh")
                ctx.result_recorded = True
                return cached

            if ctx.stale_if_error:
                ctx.stale_entry = await cache_manager.get_entry(
                    cache, ctx.key, allow_stale=True
                )

        except Exception as exc:
            logger.warning("cache_read_error", tool=ctx.tool_name, error=str(exc))

        # --- Execute tool ---
        try:
            result = await call_next()

        except Exception as exc:
            # Serve stale cache on error
            if ctx.stale_if_error and ctx.stale_entry is not None:
                self._record_stale(ctx, reason=str(exc))
                ctx.result_recorded = True
                return ctx.stale_entry.value
            raise

        # --- Cache write ---
        if result is not None:
            try:
                await cache_manager.set(
                    cache,
                    ctx.key,
                    result,
                    ctx.cache_ttl,
                    tags=ctx.entry_tags,
                    stale_ttl=ctx.stale_ttl,
                )

            except Exception as exc:
                logger.warning("cache_write_error", tool=ctx.tool_name, error=str(exc))

        return result

    def _record_hit(self, ctx: ToolContext, hit_kind: str) -> None:
        ms = (time.monotonic() - ctx.start) * 1000
        logger.info(
            "cache_hit",
            tool=ctx.tool_name,
            cache=ctx.cache_backend,
            duration_ms=round(ms, 2),
            stale=False,
        )
        metrics.record_cache_hit(
            tool=ctx.tool_name, cache=ctx.cache_backend or "none", hit_kind=hit_kind
        )
        metrics.record_tool_result(
            tool=ctx.tool_name,
            status="cached",
            duration_s=time.monotonic() - ctx.start,
            cache=ctx.cache_backend,
            cached=True,
        )

    def _record_stale(self, ctx: ToolContext, reason: str) -> None:
        logger.warning(
            "cache_stale_served",
            tool=ctx.tool_name,
            cache=ctx.cache_backend,
            reason=reason,
        )
        metrics.record_cache_hit(
            tool=ctx.tool_name, cache=ctx.cache_backend or "none", hit_kind="stale"
        )
        metrics.record_tool_result(
            tool=ctx.tool_name,
            status="stale",
            duration_s=time.monotonic() - ctx.start,
            cache=ctx.cache_backend,
            cached=True,
        )


class RetryMiddleware(Middleware):
    """Retry loop with configurable count and exponential backoff.

    Propagates the original exception type when all retries are exhausted
    (does not wrap it in RuntimeError).
    """

    async def process(self, ctx: ToolContext, call_next: Callable[[], Any]) -> Any:
        last_error: Exception | None = None

        for attempt in range(ctx.retry_count + 1):
            try:
                return await call_next()

            except CircuitOpenError:
                raise

            except Exception as exc:
                last_error = exc
                if attempt == ctx.retry_count:
                    break

                logger.warning(
                    "tool_retry",
                    tool=ctx.tool_name,
                    attempt=attempt + 1,
                    of=ctx.retry_count + 1,
                    reason=str(exc),
                )
                metrics.record_retry(tool=ctx.tool_name)
                await asyncio.sleep(ctx.retry_delay * (2**attempt))

        # All retries exhausted -- propagate the original exception
        assert last_error is not None
        raise last_error


class CircuitBreakerMiddleware(Middleware):
    """Circuit breaker protection around tool execution.

    Wraps RetryMiddleware so that only failures that survive all retries
    count toward the threshold, and so that an open circuit blocks retries.
    """

    async def process(self, ctx: ToolContext, call_next: Callable[[], Any]) -> Any:
        if not ctx.circuit_breaker or ctx.breaker is None:
            return await call_next()

        try:
            ctx.breaker.before_call()

        except CircuitOpenError as exc:
            logger.warning(
                "circuit_rejected",
                tool=ctx.tool_name,
                retry_after=round(exc.retry_after, 2),
            )
            metrics.record_circuit_state(tool=ctx.tool_name, state="open")

            # CacheMiddleware serves the stale entry, if any
            raise

        try:
            result = await call_next()
            ctx.breaker.record_success()
            metrics.record_circuit_state(tool=ctx.tool_name, state="closed")
            return result

        except CircuitOpenError:
            # Do not count circuit-open rejections as failures; they are a control signal, not an execution failure.
            raise

        except Exception:
            ctx.breaker.record_failure()
            metrics.record_circuit_state(tool=ctx.tool_name, state=ctx.breaker.state)
            raise

        finally:
            ctx.breaker.finish_attempt()


class CoalescingMiddleware(Middleware):
    """Request coalescing -- collapse concurrent identical calls into one."""

    _coalescer = RequestCoalescer()

    async def process(self, ctx: ToolContext, call_next: Callable[[], Any]) -> Any:
        if not ctx.coalesce:
            return await call_next()

        if ctx.blocking:
            return await self._coalescer.execute_blocking(ctx.key, call_next)

        return await self._coalescer.execute(ctx.key, lambda: call_next())


def _call(func: Callable[..., Any], kwargs: dict[str, Any]) -> Any:
    """
    Call a function with arguments bound by name.

    Args:
        func: Target function.
        kwargs: Bound arguments, those of `*args` grouped under its name.

    Returns:
        Function result.
    """

    parameters = inspect.signature(func).parameters.values()
    if all(
        param.kind not in (param.POSITIONAL_ONLY, param.VAR_POSITIONAL)
        for param in parameters
    ):
        return func(**kwargs)

    args: list[Any] = []
    named = dict(kwargs)
    for param in parameters:
        if param.name not in named or param.kind is param.KEYWORD_ONLY:
            break
        if param.kind is param.VAR_POSITIONAL:
            args.extend(named.pop(param.name))
            break
        args.append(named.pop(param.name))

    return func(*args, **named)


async def _run_in_thread(func: Callable[..., Any], kwargs: dict[str, Any]) -> Any:
    """
    Run a blocking function in a daemon thread.

    Unlike asyncio.to_thread, a timed-out call does not delay loop shutdown.
    The thread itself cannot be killed and ends with the function.

    Args:
        func: Blocking function.
        kwargs: Function arguments.

    Returns:
        Function result.
    """

    loop = asyncio.get_running_loop()
    future: asyncio.Future[Any] = loop.create_future()
    context = contextvars.copy_context()

    def deliver(result: Any, error: BaseException | None) -> None:
        if future.done():
            return
        if error is not None:
            future.set_exception(error)
        else:
            future.set_result(result)

    def target() -> None:
        result, error = None, None
        try:
            result = context.run(_call, func, kwargs)
        except BaseException as exc:
            error = exc

        # The loop may already be closed when the call has timed out
        with contextlib.suppress(RuntimeError):
            loop.call_soon_threadsafe(deliver, result, error)

    threading.Thread(target=target, name="toolops-sync-tool", daemon=True).start()
    return await future


class ToolExecutor:
    """Orchestrates middleware execution in a pipeline."""

    def __init__(self, middlewares: list[Middleware]) -> None:
        self._middlewares = middlewares

    async def _call_tool(self, ctx: ToolContext, func: Callable[..., Any]) -> Any:
        """
        Call the user function, within the timeout if there is one.

        Args:
            ctx: Tool execution context.
            func: The user\'s tool function.

        Returns:
            Tool execution result.
        """

        if not ctx.timeout:
            result = _call(func, ctx.kwargs)
            return await result if inspect.isawaitable(result) else result

        if inspect.iscoroutinefunction(func):
            return await asyncio.wait_for(_call(func, ctx.kwargs), timeout=ctx.timeout)

        result = await asyncio.wait_for(
            _run_in_thread(func, ctx.kwargs), timeout=ctx.timeout
        )
        if inspect.isawaitable(result):
            return await asyncio.wait_for(result, timeout=ctx.timeout)

        return result

    async def execute(self, ctx: ToolContext, func: Callable[..., Any]) -> Any:
        """
        Execute the middleware pipeline, ending with the user function.

        Args:
            ctx: Tool execution context.
            func: The user\'s tool function.

        Returns:
            Tool execution result.
        """

        async def run_from(index: int) -> Any:
            if index < len(self._middlewares):
                # Each layer keeps its own position, so a retry replays the rest
                return await self._middlewares[index].process(
                    ctx, lambda: run_from(index + 1)
                )

            return await self._call_tool(ctx, func)

        return await run_from(0)


DEFAULT_PIPELINE: list[type[Middleware]] = [
    FallbackMiddleware,  # 1st: catch all errors from upstream
    LoggingMiddleware,  # 2nd: log every call
    CacheMiddleware,  # 3rd: cache lookup / write
    CircuitBreakerMiddleware,  # 4th: count failures after retries
    RetryMiddleware,  # 5th: retry with backoff
    CoalescingMiddleware,  # 6th: dedup right before execution
]


def build_executor(
    middleware_classes: list[type[Middleware]] | None = None,
) -> ToolExecutor:
    """
    Build a ToolExecutor with the given middleware classes.

    Args:
        middleware_classes: Ordered list of middleware classes.
                           Defaults to DEFAULT_PIPELINE.

    Returns:
        Configured ToolExecutor instance.
    """

    classes = middleware_classes or DEFAULT_PIPELINE
    return ToolExecutor([cls() for cls in classes])
