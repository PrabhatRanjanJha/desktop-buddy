"""The interface every language-model backend must follow.

The rest of the app only knows about LLMProvider. Swapping Ollama for another
runtime, or for an opt-in cloud model, means writing one new class.
"""
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class LLMMessage:
    role: Literal["system", "user", "assistant"]
    content: str


class LLMProvider(ABC):
    @abstractmethod
    def stream_chat(self, messages: list[LLMMessage]) -> AsyncIterator[str]:
        """Yield the reply in small pieces as the model generates it."""

    async def warm_up(self) -> None:
        """Optional: load the model ahead of the first real request."""