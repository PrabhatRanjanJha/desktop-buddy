"""The interface every language-model backend must follow.

The rest of the app only knows about LLMProvider. Swapping Ollama for another
runtime, or for an opt-in cloud model, means writing one new class.
"""
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Literal


@dataclass(frozen=True)
class LLMMessage:
    role: Literal["system", "user", "assistant", "tool"]
    content: str
    name: str | None = None


@dataclass(frozen=True)
class TextDelta:
    text: str


@dataclass(frozen=True)
class ToolCallRequest:
    id: str
    name: str
    arguments: dict[str, Any]


LLMStreamEvent = TextDelta | ToolCallRequest


class LLMProvider(ABC):
    @abstractmethod
    def stream_chat(self, messages: list[LLMMessage]) -> AsyncIterator[str]:
        """Yield the reply in small pieces as the model generates it."""

    async def warm_up(self) -> None:
        """Optional: load the model ahead of the first real request."""

    @abstractmethod
    def stream_agent_events(
        self,
        messages: list[LLMMessage],
        tools: list[dict[str, Any]],
    ) -> AsyncIterator[LLMStreamEvent]:
        """Yield text and tool-call events for the agent loop."""