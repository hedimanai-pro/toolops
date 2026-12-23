"""
Name: test_decorators.py

Description: Tests for ToolOps decorators and key generation.

Last_updated: 2026-12-23

Updated_by: Hedi Manai
Github: https://github.com/hedimanai-pro
LinkedIn: https://www.linkedin.com/in/hedimanai

Note: This project is open source for knowledge sharing
"""

import asyncio
import itertools
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum, Flag

import numpy as np
import pytest
from pydantic import BaseModel, Field, SecretStr

from toolops import build_cache_key, cache_manager, readonly, sideeffect, stateful, tool
from toolops.cache import MemoryCache
from toolops.decorators import _mask_sensitive_params


@pytest.mark.asyncio
async def test_tool_decorator_initialization_variants():
    """Test all shortcut decorators and their default configs."""
    cache_manager.register("memory", MemoryCache(), is_default=True)

    @tool(cache_backend="memory")
    async def t1():
        return 1

    @readonly(cache_backend="memory")
    async def t2():
        return 2

    @sideeffect()
    async def t3():
        return 3

    @stateful(cache_backend="memory")
    async def t4():
        return 4

    assert await t1() == 1
    assert await t2() == 2
    assert await t3() == 3
    assert await t4() == 4


@pytest.mark.asyncio
async def test_f001_ac2_sensitive_params_isolate_cache_entries():
    """F-001.AC2: a result is never shared between two credentials."""
    cache_manager.register("memory", MemoryCache(), is_default=True)

    @readonly(cache_backend="memory", sensitive_params=["api_key"])
    async def call_api(api_key: str, query: str):
        if api_key != "secret1":
            raise PermissionError("denied")
        return f"result_{query}"

    assert await call_api(api_key="secret1", query="test") == "result_test"
    assert await call_api(api_key="secret1", query="test") == "result_test"

    with pytest.raises(PermissionError, match="denied"):
        await call_api(api_key="secret2", query="test")

    stats = await cache_manager.stats()
    assert stats["memory"]["hits"] == 1
    assert "secret1" not in "".join(cache_manager.backend("memory")._store)


def test_build_cache_key_logic():
    """Test the low-level cache key construction logic."""
    from toolops.decorators import build_cache_key

    # Standard key
    k1 = build_cache_key("foo", {"a": 1, "b": 2}, None)
    k2 = build_cache_key("foo", {"b": 2, "a": 1}, None)
    assert k1 == k2

    # Selective key
    k3 = build_cache_key("foo", {"a": 1, "b": 2}, ["a"])
    k4 = build_cache_key("foo", {"a": 1, "c": 3}, ["a"])
    assert k3 == k4
    assert k3 != k1


def test_mask_params_logic():
    """Test the sensitive parameter masking for logs."""
    from toolops.decorators import _mask_sensitive_params

    params = {"query": "hello", "api_key": "secret123", "user_password": "p1"}
    masked = _mask_sensitive_params(params)

    assert masked["query"] == "hello"
    assert masked["api_key"] == "***MASKED***"
    assert masked["user_password"] == "***MASKED***"


@pytest.mark.asyncio
async def test_f001_ac1_sensitive_values_are_masked_in_logs(caplog):
    """F-001.AC1: sensitive values never reach the structured logs."""

    @sideeffect(sensitive_params=["session"])
    async def login(session: str, password: str, headers: dict, city: str) -> str:
        return city

    with caplog.at_level("INFO", logger="toolops"):
        await login(
            "SENTINEL_A", "SENTINEL_B", {"Authorization": "SENTINEL_C"}, "Paris"
        )

    assert "SENTINEL" not in caplog.text
    assert "***MASKED***" in caplog.text
    assert "Paris" in caplog.text


@pytest.mark.asyncio
async def test_f001_ac3_same_name_tools_stay_isolated():
    """F-001.AC3: tools sharing a name keep separate caches and breakers."""
    cache_manager.register("memory", MemoryCache(), is_default=True)

    def build(module: str, fail: bool):
        async def search(q: str) -> str:
            if fail:
                raise ValueError("down")
            return module

        search.__module__ = module
        return readonly(circuit_breaker=True, circuit_failure_threshold=1)(search)

    first, second = build("pkg.first", False), build("pkg.second", False)
    broken = build("pkg.broken", True)

    assert await first("x") == "pkg.first"
    with pytest.raises(ValueError, match="down"):
        await broken("x")
    assert await second("x") == "pkg.second"


@pytest.mark.asyncio
async def test_f001_ac17_default_argument_shares_cache_key():
    """F-001.AC17: omitting a default or passing it gives the same key."""
    cache_manager.register("memory", MemoryCache(), is_default=True)
    calls = 0

    @readonly()
    async def fetch(page: int, size: int = 1) -> int:
        nonlocal calls
        calls += 1
        return size

    await fetch(1)
    await fetch(1, 1)
    await fetch(page=1, size=1)
    assert calls == 1

    await fetch(1, 2)
    await fetch(1, True)
    assert calls == 3


class _Account:
    """Object identified only by its memory address."""

    def __init__(self, user: str) -> None:
        self.user = user

    @readonly()
    def sync_orders(self) -> str:
        return self.user

    @readonly()
    async def async_orders(self) -> str:
        return self.user

    @readonly(cache_key_params=["user_id"])
    async def orders_of(self, user_id: str) -> int:
        return next(_calls)


_calls = itertools.count()


def test_f003_ac1_methods_never_share_results_between_objects(caplog):
    """F-003.AC1: an object created per request never gets another one's data."""
    cache_manager.register("memory", MemoryCache())
    users = [f"user{i}" for i in range(200)]

    assert [_Account(user).sync_orders() for user in users] == users
    assert "cache_key_params" in caplog.text

    async def requests() -> list[str]:
        return [await _Account(user).async_orders() for user in users]

    assert asyncio.run(requests()) == users


@pytest.mark.asyncio
async def test_f003_ac1_key_params_keep_methods_cacheable():
    """F-003.AC1: cache_key_params still shares results between instances."""
    cache_manager.register("memory", MemoryCache())

    first = await _Account("a").orders_of("alice")
    assert await _Account("b").orders_of("alice") == first
    assert await _Account("b").orders_of("bob") != first


@pytest.mark.asyncio
async def test_f003_ac2_large_arrays_get_their_own_result():
    """F-003.AC2: arrays whose text form is shortened are not mixed up."""
    cache_manager.register("memory", MemoryCache())

    @readonly(coalesce=True)
    async def total(values):
        return float(values.sum())

    zeros = np.zeros(5000)
    changed = zeros.copy()
    changed[2500] = 7

    assert await asyncio.gather(total(zeros), total(changed)) == [0.0, 7.0]
    assert await total(values=changed) == 7.0


def test_f003_ac3_secrets_in_lists_are_masked():
    """F-003.AC3: secrets nested in lists and tuples are masked."""
    masked = _mask_sensitive_params(
        {"headers": [{"token": "S3CRET"}], "pairs": ({"password": "S3CRET"}, 1)}
    )

    assert "S3CRET" not in str(masked)


@pytest.mark.parametrize("option", [{"cache_backend": "memory"}, {"coalesce": True}])
def test_f003_ac4_generators_cannot_be_cached(option):
    """F-003.AC4: a generator cannot be cached or shared, only decorated."""

    def rows():
        yield 1

    async def async_rows():
        yield 1

    for function in (rows, async_rows):
        with pytest.raises(TypeError, match="generator"):
            tool(**option)(function)

    assert list(sideeffect()(rows)()) == [1]


def test_f003_ac10_wrong_positional_arguments_are_rejected():
    """F-003.AC10: extra and duplicate arguments raise TypeError."""

    @sideeffect()
    def pair(a, b=0):
        return a, b

    with pytest.raises(TypeError, match="positional argument"):
        pair(1, 2, 3)
    with pytest.raises(TypeError, match="multiple values"):
        pair(1, a=2)
    assert pair(1, b=2) == (1, 2)


def test_f003_ac11_every_parameter_kind_is_supported():
    """F-003.AC11: *args and positional-only parameters reach the tool."""

    @sideeffect(timeout=5)
    def every_kind(a, /, b, *rest, c=0, **extra):
        return a, b, rest, c, extra

    @sideeffect()
    def optional(a=1, /, b=2):
        return a, b

    assert every_kind(1, 2, 3, 4, c=5, d=6) == (1, 2, (3, 4), 5, {"d": 6})
    assert every_kind(1, b=2) == (1, 2, (), 0, {})
    assert optional(b=3) == (1, 3)


def test_f003_ac12_dictionaries_with_any_keys_are_accepted():
    """F-003.AC12: non-text dictionary keys neither fail nor collide."""
    cache_manager.register("memory", MemoryCache())

    @readonly()
    def size(grid):
        return [type(key).__name__ for key in grid]

    assert size({(1, 2): 3}) == ["tuple"]
    assert size({1: 0}) == ["int"]
    assert size({"1": 0}) == ["str"]


class _Login(BaseModel):
    user: str = Field(exclude=True)


class _Secret(BaseModel):
    value: SecretStr


@dataclass
class _Session:
    region: str

    def __post_init__(self) -> None:
        self.user = None


class _Mode(Enum):
    FAST = 1
    SAFE = 2

    def __str__(self) -> str:
        return "mode"


class _Rights(Flag):
    READ = 1
    WRITE = 2
    ADMIN = 4


def _session(user: str) -> _Session:
    session = _Session("eu")
    session.user = user
    return session


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (_Login(user="a"), _Login(user="b")),
        (_session("a"), _session("b")),
        (_Mode.FAST, _Mode.SAFE),
        (_Rights.READ | _Rights.WRITE, _Rights.READ | _Rights.ADMIN),
        (
            datetime(2026, 1, 1, tzinfo=timezone(timedelta(hours=1), "CET")),
            datetime(2026, 1, 1, tzinfo=timezone(timedelta(hours=1), "BST")),
        ),
        ({1, 2}, {1, 3}),
        (b"a", "b'a'"),
    ],
)
def test_f003_ac1_look_alike_arguments_have_different_keys(first, second):
    """F-003.AC1: values that look alike once displayed are told apart."""
    assert build_cache_key("t", {"x": first}, None) == build_cache_key(
        "t", {"x": first}, None
    )
    assert build_cache_key("t", {"x": first}, None) != build_cache_key(
        "t", {"x": second}, None
    )


def test_f003_ac1_hidden_secrets_are_never_part_of_a_key():
    """F-003.AC1: a value that hides its content is refused."""
    with pytest.raises(TypeError, match="cache_key_params"):
        build_cache_key("t", {"x": _Secret(value=SecretStr("a"))}, None)
