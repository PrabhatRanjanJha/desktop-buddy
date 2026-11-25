import ollama

from ai.provider import LLMMessage, LLMProvider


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
        stream = await self._client.chat(
            model=self._model,
            messages=[{"role": m.role, "content": m.content} for m in messages],
            stream=True,
            think=False,  # reasoning tokens cost minutes on a CPU
            keep_alive=self._keep_alive,
        )
        async for chunk in stream:
            piece = chunk.message.content
            if piece:
                yield piece

    async def warm_up(self) -> None:
        # An empty prompt loads the model into memory without generating anything.
        await self._client.generate(model=self._model, prompt="", keep_alive=self._keep_alive)