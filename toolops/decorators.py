"""
Name: decorators.py

Description: Resilience and efficiency decorators for tool execution.

Last_updated: 2026-12-23

Updated_by: Hedi Manai
Github: https://github.com/hedimanai-pro
LinkedIn: https://www.linkedin.com/in/hedimanai

Note: This project is open source for knowledge sharing
"""

from __future__ import annotations

import asyncio
import contextvars
import functools
import hashlib
import inspect
import json
from collections.abc import Coroutine
from concurrent.futures import ThreadPoolExecutor
from dataclasses import fields, is_dataclass
from datetime import date, time, timedelta
from enum import Enum
from numbers import Number
from pathlib import PurePath
from typing import Any, Callable
from uuid import UUID

from toolops.cache import cache_manager
from toolops.logger import logger
from toolops.middlewares import ToolContext, build_executor
from toolops.observability import metrics
from toolops.resilience import CircuitBreaker

_circuit_breakers: dict[str, CircuitBreaker] = {}

# Stale window added to the TTL when stale_if_error is used without stale_ttl.
_DEFAULT_STALE_WINDOW = 86_400

# Types whose text form always identifies the value.
_TEXT_TYPES = (
    date,
    time,
    timedelta,
    Number,
    UUID,
    PurePath,
    bytes,
    bytearray,
)


def _stable(value: Any) -> Any:
    """
    Convert an argument to JSON data that identifies it without ambiguity.

    Args:
        value: Tool argument.

    Returns:
        JSON-compatible data, different for different values.

    Raises:
        TypeError: If the value cannot be identified, such as an object known
            only by its memory address or an array shortened when displayed.
    """

    if value is None or isinstance(value, (str, int, float)):
        return value

    if isinstance(value, (list, tuple)):
        return [_stable(item) for item in value]

    if isinstance(value, dict) and all(isinstance(key, str) for key in value):
        return {key: _stable(item) for key, item in value.items()}

    if isinstance(value, dict):
        content: Any = [[_stable(key), _stable(item)] for key, item in value.items()]
    elif isinstance(value, (set, frozenset)):
        content = sorted((_stable(item) for item in value), key=json.dumps)
    elif is_dataclass(value) and not isinstance(value, type):
        declared = {f.name: getattr(value, f.name) for f in fields(value)}
        content = _stable({**declared, **getattr(value, "__dict__", {})})
    elif not isinstance(value, type) and callable(getattr(value, "model_dump", None)):
        # Pydantic: model_dump() may omit or mask fields, these never do
        content = [
            _stable(getattr(value, attribute, None))
            for attribute in ("__dict__", "__pydantic_extra__", "__pydantic_private__")
        ]
    elif isinstance(value, Enum):
        content = [value.name, _stable(value.value)]
    elif isinstance(value, _TEXT_TYPES):
        content = repr(value)
    else:
        raise TypeError(
            f"'{type(value).__name__}' cannot be part of a cache key. "
            "List the parameters that identify the call in cache_key_params."
        )

    type_name = f"{type(value).__module__}.{type(value).__qualname__}"
    return {"__type__": type_name, "value": content}


def _cache_key(
    name: str,
    kwargs: dict[str, Any],
    key_params: list[str] | None,
    sensitive_params: list[str] | None = None,
) -> str:
    """
    Generate a stable, SHA-256 hashed cache key for a tool call.

    Prevents sensitive data (tokens, PII) from appearing in plaintext
    in cache keys and logs. Added in v0.2.0.

    Sensitive values take part in the hash, so that a result obtained with
    one credential is never served to another.

    Args:
        name: Tool identifier (the `__toolops__` attribute of a decorated tool).
        kwargs: Bound tool arguments.
        key_params: Specific parameters to include.
        sensitive_params: Kept for backward compatibility, has no effect.

    Returns:
        SHA-256 hashed key string (hex digest).

    Raises:
        TypeError: If an argument cannot be identified reliably.
    """

    if key_params:
        pairs = [[p, _stable(kwargs[p])] for p in key_params if p in kwargs]
    else:
        pairs = [[k, _stable(v)] for k, v in sorted(kwargs.items())]

    raw = f"{name}:{json.dumps(pairs)}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


build_cache_key = _cache_key


# Parameter names commonly containing sensitive data — auto-masked in logs.
_SENSITIVE_PARAM_NAMES = frozenset(
    {
        "token",
        "api_key",
        "apikey",
        "password",
        "secret",
        "auth",
        "authorization",
        "key",
        "credential",
        "credentials",
        "access_token",
        "refresh_token",
        "private_key",
        "bearer",
    }
)


def _semantic_key(
    name: str,
    kwargs: dict[str, Any],
    key_params: list[str] | None,
    sensitive_params: list[str] | None = None,
) -> str:
    """
    Generate a cache key whose question stays readable by the embedder.

    The question is the first non-sensitive text argument. Everything else is
    hashed into the scope, which must match exactly.

    Args:
        name: Tool identifier.
        kwargs: Bound tool arguments.
        key_params: Specific parameters to include.
        sensitive_params: Parameter names never sent to the embedder.

    Returns:
        Key formatted as `<scope hash>:[[<param>, <question>]]`.
    """

    question = next(
        (
            param
            for param in key_params or kwargs
            if isinstance(kwargs.get(param), str)
            and param not in (sensitive_params or [])
            and _SENSITIVE_PARAM_NAMES.isdisjoint(
                {param.lower(), *param.lower().split("_")}
            )
        ),
        None,
    )
    if question is None:
        return f"{_cache_key(name, kwargs, key_params)}:[[]]"

    params = [param for param in key_params or kwargs if param != question]
    others = {param: kwargs[param] for param in params if param in kwargs}
    scope = _cache_key(f"{name}:{question}", others, None)
    return f"{scope}:{json.dumps([[question, kwargs[question]]])}"


def _mask_sensitive_params(
    kwargs: dict[str, Any], sensitive_params: list[str] | None = None
) -> dict[str, Any]:
    """
    Return a copy of kwargs with sensitive values masked for logging.

    Any parameter whose name contains a known sensitive keyword
    has its value replaced with '***MASKED***', including in nested
    dictionaries and lists.

    Args:
        kwargs: Original tool arguments.
        sensitive_params: Additional parameter names to mask.

    Returns:
        Sanitized arguments safe for logging.
    """

    def mask_nested(value: Any) -> Any:
        if isinstance(value, dict):
            return _mask_sensitive_params(value, sensitive_params)
        if isinstance(value, (list, tuple)):
            return [mask_nested(item) for item in value]
        return value

    masked: dict[str, Any] = {}
    for name, value in kwargs.items():
        # JSON logs reject other key types, such as tuples
        key = name if isinstance(name, (str, int, float)) else str(name)
        lower_key = str(key).lower()
        if key in (sensitive_params or []) or any(
            s in lower_key for s in _SENSITIVE_PARAM_NAMES
        ):
            masked[key] = "***MASKED***"
        else:
            masked[key] = mask_nested(value)
    return masked


def _bind(
    func: Callable[..., Any], args: tuple[Any, ...], kwargs: dict[str, Any]
) -> dict[str, Any]:
    """
    Bind positional and keyword arguments to function parameters.

    Args:
        func: Target function.
        args: Positional arguments.
        kwargs: Keyword arguments.

    Returns:
        Dictionary of all bound parameters, in signature order. The values of
        `*args` are grouped under its name.

    Raises:
        TypeError: If a positional argument is duplicated or in excess.
    """

    parameters = inspect.signature(func).parameters
    params = list(parameters)
    positional = [
        name
        for name, param in parameters.items()
        if param.kind in (param.POSITIONAL_ONLY, param.POSITIONAL_OR_KEYWORD)
    ]
    variadic = [n for n, p in parameters.items() if p.kind is p.VAR_POSITIONAL]
    merged = dict(kwargs)

    for name, value in zip(positional, args):
        if name in merged:
            raise TypeError(
                f"{func.__name__}() got multiple values for argument '{name}'"
            )
        merged[name] = value

    extra = args[len(positional) :]
    if extra and not variadic:
        raise TypeError(
            f"{func.__name__}() takes {len(positional)} positional arguments "
            f"but {len(args)} were given"
        )
    if extra:
        merged[variadic[0]] = extra

    ordered = {name: merged[name] for name in params if name in merged}
    return {**ordered, **merged}


def _fill_defaults(func: Callable[..., Any], kwargs: dict[str, Any]) -> dict[str, Any]:
    """
    Add the default value of omitted arguments.

    Args:
        func: Target function.
        kwargs: Bound tool arguments.

    Returns:
        Every argument the function receives, in signature order.
    """

    defaults = {
        name: param.default
        for name, param in inspect.signature(func).parameters.items()
        if param.default is not inspect._empty
    }
    return _bind(func, (), {**defaults, **kwargs})


def _drop_defaults(func: Callable[..., Any], kwargs: dict[str, Any]) -> dict[str, Any]:
    """
    Remove arguments equal to their default value.

    Gives the same cache key whether a default is omitted or passed, without
    writing default objects into the keys of persistent caches.

    Args:
        func: Target function.
        kwargs: Bound tool arguments.

    Returns:
        Arguments that differ from the function defaults.
    """

    parameters = inspect.signature(func).parameters

    def is_default(name: str, value: Any) -> bool:
        if name not in parameters or parameters[name].default is inspect._empty:
            return False
        default = parameters[name].default
        try:
            return value is default or json.dumps(_stable(value)) == json.dumps(
                _stable(default)
            )
        except TypeError:
            return False

    return {k: v for k, v in kwargs.items() if not is_default(k, v)}


def _call_key(
    func: Callable[..., Any],
    tool_id: str,
    kwargs: dict[str, Any],
    *,
    semantic: bool,
    key_params: list[str] | None,
    sensitive_params: list[str] | None,
) -> str:
    """
    Generate the cache key of a call.

    Args:
        func: Target function.
        tool_id: Unique tool identifier.
        kwargs: Bound tool arguments.
        semantic: Whether the backend matches questions by meaning.
        key_params: Specific parameters to include.
        sensitive_params: Parameter names never sent to the embedder.

    Returns:
        Cache key.

    Raises:
        TypeError: If an argument cannot be identified reliably.
    """

    explicit = _drop_defaults(func, kwargs)
    if not semantic:
        return _cache_key(tool_id, explicit, key_params)

    # The question may be a default value, so text defaults are kept
    arguments = {
        name: value
        for name, value in _fill_defaults(func, kwargs).items()
        if name in explicit or isinstance(value, str)
    }
    return _semantic_key(tool_id, arguments, key_params, sensitive_params)


def _run_blocking(coroutine: Coroutine[Any, Any, Any]) -> Any:
    """
    Run a coroutine to completion from synchronous code.

    Args:
        coroutine: Coroutine to run.

    Returns:
        Coroutine result.
    """

    try:
        asyncio.get_running_loop()

    except RuntimeError:
        return asyncio.run(coroutine)

    # Waiting on the running loop from its own thread would deadlock
    context = contextvars.copy_context()
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(context.run, asyncio.run, coroutine).result()


def _resolve_cache_tags(
    tool_name: str,
    kwargs: dict[str, Any],
    cache_tags: list[str] | Callable[[dict[str, Any]], list[str]] | None,
) -> list[str]:
    """
    Resolve cache tags from static list or dynamic function.

    Args:
        tool_name: Tool name.
        kwargs: Tool arguments.
        cache_tags: Tag source.

    Returns:
        Sorted list of tags.
    """

    dynamic_tags = cache_tags(kwargs) if callable(cache_tags) else (cache_tags or [])
    return sorted({f"tool:{tool_name}", *[str(tag) for tag in dynamic_tags]})


def _breaker_for(
    tool_id: str, tool_name: str, *, failure_threshold: int, recovery_timeout: float
) -> CircuitBreaker:
    """
    Get or create a circuit breaker for a tool.

    Args:
        tool_id: Unique tool identifier.
        tool_name: Tool name.
        failure_threshold: Threshold to open.
        recovery_timeout: Recovery wait time.

    Returns:
        CircuitBreaker instance.
    """

    breaker = _circuit_breakers.get(tool_id)

    if breaker is None:
        breaker = CircuitBreaker(
            tool_name,
            failure_threshold=failure_threshold,
            recovery_timeout=recovery_timeout,
        )
        _circuit_breakers[tool_id] = breaker

    return breaker


def tool(
    name: str | None = None,
    *,
    cache_backend: str | None = None,
    cache_ttl: int = 3600,
    cache_key_params: list[str] | None = None,
    cache_tags: list[str] | Callable[[dict[str, Any]], list[str]] | None = None,
    sensitive_params: list[str] | None = None,
    stale_if_error: bool = False,
    stale_ttl: int | None = None,
    coalesce: bool = False,
    timeout: float | None = None,
    retry_count: int = 0,
    retry_delay: float = 1.0,
    fallback: Callable[..., Any] | Any | None = None,
    circuit_breaker: bool = False,
    circuit_failure_threshold: int = 5,
    circuit_recovery_timeout: float = 30.0,
    tags: list[str] | None = None,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """
    Universal decorator for AI agent tools.

    Args:
        name: Tool name.
        cache_backend: Cache backend name.
        cache_ttl: Cache TTL.
        cache_key_params: Params for key.
        cache_tags: Tags for invalidation.
        sensitive_params: Param names to mask in logs.
        stale_if_error: Serve stale on error.
        stale_ttl: Stale window TTL.
        coalesce: Collapse concurrent calls.
        timeout: Execution timeout.
        retry_count: Retries on failure.
        retry_delay: Delay between retries.
        fallback: Fallback handler.
        circuit_breaker: Enable circuit breaker.
        circuit_failure_threshold: Breaker threshold.
        circuit_recovery_timeout: Breaker recovery.
        tags: Metric/log tags.

    Returns:
        Tool decorator.

    Raises:
        TypeError: If a generator is decorated with a cache or coalescing.
    """

    if stale_if_error and stale_ttl is None:
        stale_ttl = cache_ttl + _DEFAULT_STALE_WINDOW

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        if (cache_backend or coalesce) and (
            inspect.isgeneratorfunction(func) or inspect.isasyncgenfunction(func)
        ):
            raise TypeError(
                f"'{func.__name__}' is a generator: its result can be read only once, "
                "so it cannot be cached or coalesced. Return a list instead."
            )

        tool_name = name or func.__name__
        tool_id = f"{func.__module__}.{name or func.__qualname__}"
        tool_tags = tags or []
        breaker = (
            _breaker_for(
                tool_id,
                tool_name,
                failure_threshold=circuit_failure_threshold,
                recovery_timeout=circuit_recovery_timeout,
            )
            if circuit_breaker
            else None
        )

        # Build the middleware pipeline for this tool (v0.2.0 — refactored from monolithic)
        _executor = build_executor()
        is_async = asyncio.iscoroutinefunction(func)

        async def _run(kwargs: dict[str, Any]) -> Any:
            key: str | None = None
            try:
                key = _call_key(
                    func,
                    tool_id,
                    kwargs,
                    semantic=cache_manager.is_semantic(cache_backend or ""),
                    key_params=cache_key_params,
                    sensitive_params=sensitive_params,
                )
            except (TypeError, RecursionError) as exc:
                if cache_backend or coalesce:
                    logger.warning("cache_skipped", tool=tool_name, reason=str(exc))

            entry_tags = _resolve_cache_tags(tool_name, kwargs, cache_tags)

            ctx = ToolContext(
                tool_name=tool_name,
                cache_backend=cache_backend if key else None,
                cache_ttl=cache_ttl,
                stale_if_error=stale_if_error,
                stale_ttl=stale_ttl,
                coalesce=coalesce and key is not None,
                timeout=timeout,
                retry_count=retry_count,
                retry_delay=retry_delay,
                fallback=fallback,
                circuit_breaker=circuit_breaker,
                tags=tool_tags,
                key=key or "",
                entry_tags=entry_tags,
                breaker=breaker,
                kwargs=kwargs,
                log_params=_mask_sensitive_params(kwargs, sensitive_params),
                blocking=not is_async,
            )

            with metrics.otel.start_span(
                f"toolops.{tool_name}",
                attributes={
                    "toolops.tool": tool_name,
                    "toolops.cache_backend": cache_backend or "none",
                },
            ):
                return await _executor.execute(ctx, func)

        if is_async:

            @functools.wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                return await _run(_bind(func, args, kwargs))

            async_wrapper.__toolops__ = tool_id  # type: ignore[attr-defined]
            async_wrapper.__toolops_name__ = tool_name  # type: ignore[attr-defined]
            return async_wrapper

        @functools.wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            return _run_blocking(_run(_bind(func, args, kwargs)))

        sync_wrapper.__toolops__ = tool_id  # type: ignore[attr-defined]
        sync_wrapper.__toolops_name__ = tool_name  # type: ignore[attr-defined]
        return sync_wrapper

    return decorator


def readonly(
    cache_backend: str = "memory",
    cache_ttl: int = 3600,
    cache_key_params: list[str] | None = None,
    cache_tags: list[str] | Callable[[dict[str, Any]], list[str]] | None = None,
    sensitive_params: list[str] | None = None,
    stale_if_error: bool = False,
    stale_ttl: int | None = None,
    coalesce: bool = False,
    timeout: float | None = None,
    retry_count: int = 0,
    retry_delay: float = 1.0,
    fallback: Callable[..., Any] | Any | None = None,
    circuit_breaker: bool = False,
    circuit_failure_threshold: int = 5,
    circuit_recovery_timeout: float = 30.0,
    tags: list[str] | None = None,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """
    Decorator for read-only tools with default memory caching.

    Args:
        cache_backend: Backend name.
        cache_ttl: TTL seconds.
        cache_key_params: Params for key.
        cache_tags: Tags for invalidation.
        sensitive_params: Param names to mask in logs.
        stale_if_error: Serve stale on error.
        stale_ttl: Stale window.
        coalesce: Collapse concurrent.
        timeout: Execution timeout.
        retry_count: Retries.
        retry_delay: Delay.
        fallback: Fallback handler.
        circuit_breaker: Breaker enable.
        circuit_failure_threshold: Threshold.
        circuit_recovery_timeout: Recovery.
        tags: Metric/log tags.

    Returns:
        ReadOnly tool decorator.
    """

    return tool(
        cache_backend=cache_backend,
        cache_ttl=cache_ttl,
        cache_key_params=cache_key_params,
        cache_tags=cache_tags,
        sensitive_params=sensitive_params,
        stale_if_error=stale_if_error,
        stale_ttl=stale_ttl,
        coalesce=coalesce,
        timeout=timeout,
        retry_count=retry_count,
        retry_delay=retry_delay,
        fallback=fallback,
        circuit_breaker=circuit_breaker,
        circuit_failure_threshold=circuit_failure_threshold,
        circuit_recovery_timeout=circuit_recovery_timeout,
        tags=(tags or []) + ["readonly"],
    )


def sideeffect(
    timeout: float | None = None,
    retry_count: int = 0,
    retry_delay: float = 1.0,
    fallback: Callable[..., Any] | Any | None = None,
    sensitive_params: list[str] | None = None,
    circuit_breaker: bool = False,
    circuit_failure_threshold: int = 5,
    circuit_recovery_timeout: float = 30.0,
    tags: list[str] | None = None,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """
    Decorator for tools with side effects (no caching).

    Args:
        timeout: Execution timeout.
        retry_count: Retries.
        retry_delay: Delay.
        fallback: Fallback handler.
        sensitive_params: Param names to mask in logs.
        circuit_breaker: Breaker enable.
        circuit_failure_threshold: Threshold.
        circuit_recovery_timeout: Recovery.
        tags: Metric/log tags.

    Returns:
        SideEffect tool decorator.
    """

    return tool(
        cache_backend=None,
        timeout=timeout,
        retry_count=retry_count,
        retry_delay=retry_delay,
        fallback=fallback,
        sensitive_params=sensitive_params,
        circuit_breaker=circuit_breaker,
        circuit_failure_threshold=circuit_failure_threshold,
        circuit_recovery_timeout=circuit_recovery_timeout,
        tags=(tags or []) + ["sideeffect"],
    )


def stateful(
    cache_backend: str = "memory",
    cache_ttl: int = 1800,
    cache_key_params: list[str] | None = None,
    cache_tags: list[str] | Callable[[dict[str, Any]], list[str]] | None = None,
    sensitive_params: list[str] | None = None,
    stale_if_error: bool = False,
    stale_ttl: int | None = None,
    timeout: float | None = None,
    retry_count: int = 1,
    retry_delay: float = 1.0,
    fallback: Callable[..., Any] | Any | None = None,
    circuit_breaker: bool = False,
    circuit_failure_threshold: int = 5,
    circuit_recovery_timeout: float = 30.0,
    tags: list[str] | None = None,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """
    Decorator for stateful tools with short-term caching and retries.

    Args:
        cache_backend: Backend name.
        cache_ttl: TTL seconds.
        cache_key_params: Params for key.
        cache_tags: Tags for invalidation.
        sensitive_params: Param names to mask in logs.
        stale_if_error: Serve stale on error.
        stale_ttl: Stale window.
        timeout: Execution timeout.
        retry_count: Retries.
        retry_delay: Delay.
        fallback: Fallback handler.
        circuit_breaker: Breaker enable.
        circuit_failure_threshold: Threshold.
        circuit_recovery_timeout: Recovery.
        tags: Metric/log tags.

    Returns:
        Stateful tool decorator.
    """

    return tool(
        cache_backend=cache_backend,
        cache_ttl=cache_ttl,
        cache_key_params=cache_key_params,
        cache_tags=cache_tags,
        sensitive_params=sensitive_params,
        stale_if_error=stale_if_error,
        stale_ttl=stale_ttl,
        timeout=timeout,
        retry_count=retry_count,
        retry_delay=retry_delay,
        fallback=fallback,
        circuit_breaker=circuit_breaker,
        circuit_failure_threshold=circuit_failure_threshold,
        circuit_recovery_timeout=circuit_recovery_timeout,
        tags=(tags or []) + ["stateful"],
    )
