import json
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from tools.registry import ToolRegistry


@dataclass(frozen=True)
class ValidatedCall:
    tool_name: str
    args: Any
    args_summary: str


@dataclass(frozen=True)
class Rejection:
    message: str


class ActionValidator:
    def __init__(self, registry: ToolRegistry, max_calls: int = 4) -> None:
        self.registry = registry
        self.max_calls = max_calls
        self._count = 0
        self._seen: set[str] = set()

    def reset(self) -> None:
        self._count = 0
        self._seen.clear()

    def validate(self, tool_name: str, arguments: dict[str, Any]) -> ValidatedCall | Rejection:
        tool = self.registry.get(tool_name)
        if tool is None:
            return Rejection(f"Unknown tool: {tool_name}")
        if self._count >= self.max_calls:
            return Rejection("Tool call limit reached")
        key = json.dumps({"tool": tool_name, "args": arguments}, sort_keys=True, ensure_ascii=True)
        if key in self._seen:
            return Rejection("Repeated identical tool call refused")

        try:
            args = tool.parameters.model_validate(arguments)
        except ValidationError as exc:
            return Rejection(f"Invalid arguments: {exc}")
        self._count += 1
        self._seen.add(key)
        summary = json.dumps(args.model_dump(), sort_keys=True, ensure_ascii=True)
        if len(summary) > 500:
            summary = summary[:500]
        return ValidatedCall(tool_name, args, summary)
