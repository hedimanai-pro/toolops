"""
Name: crewai.py

Description: CrewAI integration bridge for ToolOps.

Last_updated: 2026-12-22

Updated_by: Hedi Manai
Github: https://github.com/hedimanai-pro
LinkedIn: https://www.linkedin.com/in/hedimanai

Note: This project is open source for knowledge sharing
"""

from __future__ import annotations

import functools
import inspect
from typing import Any, Callable


def as_crewai_tool(
    func: Callable[..., Any], *, name: str | None = None, description: str | None = None
) -> Any:
    """
    Wrap a function as a CrewAI-compatible tool.

    Args:
        func: Target function.
        name: Optional tool name.
        description: Optional tool description.

    Returns:
        CrewAI Tool instance.
    """

    try:
        from crewai.tools import tool as crew_tool
    except ImportError as exc:
        raise ImportError("CrewAI integration requires crewai.") from exc

    tool_name = name or func.__name__
    tool_description = description or inspect.getdoc(func) or tool_name

    # CrewAI reads the arguments and description from the function itself,
    # and awaits coroutines in both run() and arun()
    @functools.wraps(func)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        return func(*args, **kwargs)

    wrapped.__doc__ = tool_description
    return crew_tool(tool_name)(wrapped)
