import ollama
import os

from ai.provider import (
    LLMMessage,
    LLMProvider,
    LLMStreamEvent,
    TextDelta,
    ToolCallRequest,
)


class OllamaProvider(LLMProvider):
    def __init__(
        self,
        model: str,
        host: str = "http://127.0.0.1:11434",  # pinned to this machine: local-first
        keep_alive: str = "10m",
    ) -> None:
        self._model = model
        self._keep_alive = keep_alive
        self._client = ollama.AsyncClient(host=host)

    async def stream_chat(self, messages: list[LLMMessage]):
        options = {"num_thread": int(os.environ.get("BUDDY_NUM_THREAD", "10"))}
        stream = await self._client.chat(
            model=self._model,
            messages=[{"role": m.role, "content": m.content} for m in messages],
            stream=True,
            think=False,  # reasoning tokens cost minutes on a CPU
            options=options,
            keep_alive=self._keep_alive,
        )
        async for chunk in stream:
            piece = chunk.message.content
            if piece:
                yield piece

    async def warm_up(self) -> None:
        # An empty prompt loads the model into memory without generating anything.
        await self._client.generate(model=self._model, prompt="", keep_alive=self._keep_alive)

    async def stream_agent_events(self, messages, tools):
        options = {
            "temperature": 0.1,
            "num_thread": int(os.environ.get("BUDDY_NUM_THREAD", "10")),
        }
        stream = await self._client.chat(
            model=self._model,
            messages=[
                {
                    "role": m.role,
                    "content": m.content,
                    **({"name": m.name} if m.name else {}),
                }
                for m in messages
            ],
            tools=tools,
            stream=True,
            think=False,
            options=options,
            keep_alive=self._keep_alive,
        )
        async for chunk in stream:
            message = chunk.message
            if message.content:
                yield TextDelta(message.content)
            for index, call in enumerate(getattr(message, "tool_calls", None) or []):
                function = call.function
                arguments = function.arguments if isinstance(function.arguments, dict) else {}
                yield ToolCallRequest(
                    id=f"tool-{index}",
                    name=function.name,
                    arguments=arguments,
                )