import pytest

from ai.provider_factory import build_provider


def test_provider_factory_default(monkeypatch):
    monkeypatch.delenv("BUDDY_PROVIDER", raising=False)
    assert build_provider("qwen3.5:2b").__class__.__name__ == "OllamaProvider"


def test_provider_factory_unknown(monkeypatch):
    monkeypatch.setenv("BUDDY_PROVIDER", "unknown")
    with pytest.raises(ValueError, match="Unknown BUDDY_PROVIDER"):
        build_provider("qwen3.5:2b")
