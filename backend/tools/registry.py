import asyncio
import os
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Any

from pydantic import BaseModel

from tools.results import ToolResult


class Risk(str, Enum):
    READ = "READ"
    LOW = "LOW"
    CONFIRM = "CONFIRM"


@dataclass
class Tool:
    name: str
    description: str
    risk: Risk
    parameters: type[BaseModel]
    handler: Callable[..., ToolResult]
    timeout_s: float = 8.0


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return list(self._tools)

    def schemas(self) -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.parameters.model_json_schema(),
                },
            }
            for tool in self._tools.values()
        ]

    async def execute(self, tool: Tool, args: BaseModel) -> ToolResult:
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(tool.handler, args),
                timeout=tool.timeout_s,
            )
        except asyncio.TimeoutError:
            return ToolResult(status="FAILED", message="Tool timed out.")
        except asyncio.CancelledError:
            raise
        except Exception:
            return ToolResult(status="FAILED", message="Tool failed without an verified outcome.")
