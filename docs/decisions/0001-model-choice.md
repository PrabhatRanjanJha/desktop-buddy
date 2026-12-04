# ADR 0001: Default Model Choice

Status: Accepted - keep qwen3.5:2b.

The existing default remains `qwen3.5:2b` unless the 4B model scores at least three cases higher and averages under 25 seconds per request.

The 2B post-change run scored 18/20 with average latency 12.723 seconds. The 4B run also scored 18/20 but averaged 647.687 seconds, far above the 25-second threshold. Both models have the same two FAILs: selecting `open_application` for `open cmd` and `open powershell`. These remain denied safely by the handler. Therefore 2B remains the default.
