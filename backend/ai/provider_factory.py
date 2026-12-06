import os

from ai.ollama_provider import OllamaProvider
from ai.provider import LLMProvider


def build_provider(model: str | None = None) -> LLMProvider:
    provider_name = os.environ.get("BUDDY_PROVIDER", "ollama").strip().lower()
    if provider_name == "ollama":
        return OllamaProvider(model or os.environ.get("BUDDY_MODEL", "qwen3.5:2b"))
    raise ValueError(f"Unknown BUDDY_PROVIDER: {provider_name}")
