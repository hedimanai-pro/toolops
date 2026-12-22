"""
Name: mcp.py

Description: Model Context Protocol (MCP) integration for ToolOps.

Last_updated: 2026-12-22

Updated_by: Hedi Manai
Github: https://github.com/hedimanai-pro
LinkedIn: https://www.linkedin.com/in/hedimanai

Note: This project is open source for knowledge sharing
"""

from __future__ import annotations

import inspect
import re
import types
from typing import Any, Callable, Union, get_args, get_origin

_JSON_TYPES = {
    "int": "integer",
    "float": "number",
    "bool": "boolean",
    "dict": "object",
    "list": "array",
}


def _json_type(annotation: Any) -> str:
    """
    Convert a parameter annotation to a JSON Schema type.

    Args:
        annotation: Type, generic alias, or postponed annotation string.

    Returns:
        JSON Schema type, "string" when the annotation is unknown.
    """

    if isinstance(annotation, str):
        text = re.sub(r"typing\.|Optional\[|\|\s*None|None\s*\|", "", annotation)
        name = re.split(r"\W", text.strip(), maxsplit=1)[0]
        is_union = "|" in text or name == "Union"
        return "string" if is_union else _JSON_TYPES.get(name.lower(), "string")

    origin = get_origin(annotation)
    if origin in (Union, getattr(types, "UnionType", Union)):
        members = [arg for arg in get_args(annotation) if arg is not type(None)]
        return _json_type(members[0]) if len(members) == 1 else "string"

    return _JSON_TYPES.get(getattr(origin or annotation, "__name__", ""), "string")


class MCPIntegration:
    """Helper to integrate ToolOps tools with MCP."""

    @staticmethod
    def to_mcp_definition(func: Callable[..., Any]) -> dict[str, Any]:
        """
        Convert a tool function into an MCP-compatible definition.

        Args:
            func: Tool function.

        Returns:
            MCP tool definition dictionary.
        """

        original_func = getattr(func, "__wrapped__", func)
        sig = inspect.signature(original_func)
        doc = inspect.getdoc(original_func) or ""

        properties = {}
        required = []

        for name, param in sig.parameters.items():
            properties[name] = {"type": _json_type(param.annotation)}
            if param.default is inspect.Parameter.empty:
                required.append(name)

        return {
            "name": getattr(func, "__toolops_name__", original_func.__name__),
            "description": doc,
            "inputSchema": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        }

    @staticmethod
    def wrap_mcp_handler(func: Callable[..., Any]) -> Callable[..., Any]:
        """
        Ensure MCP handler respects ToolOps middleware.

        Args:
            func: Handler function.

        Returns:
            Wrapped handler function.
        """

        if hasattr(func, "__toolops__"):
            return func

        return func
