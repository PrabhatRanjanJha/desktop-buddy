# Architecture

Electron owns the transparent UI and generates a launch-specific token. The FastAPI backend accepts localhost WebSocket connections only, verifies Origin, requires authentication within three seconds, and runs the agent loop.

The agent uses an Ollama provider, a strict tool registry, per-tool Pydantic validation, centralized risk policy, approval management, audit logging, and a validated state machine. Tool handlers perform synchronous Windows or browser operations in worker threads.

The four normal tools are `get_active_window`, `search_files`, `open_application`, and `browser_search`. `debug_confirm_demo` is added only by `BUDDY_DEV_TOOLS=1`.

Provider selection uses `BUDDY_PROVIDER` through `ai/provider_factory.py`; currently only `ollama` is implemented. `BUDDY_CLOUD_ALLOWED=0` is an opt-in future-cloud configuration flag and is not used by a provider.
