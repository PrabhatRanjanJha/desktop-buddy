# Agent Design

The agent loop allows four model steps per user request. It streams text, validates model tool calls, applies permissions, optionally asks for approval, executes one handler in a worker thread, audits the result, and returns a labeled tool-role result to the model.

Tool data is truncated to approximately 1,200 characters and is explicitly marked as untrusted data. The model cannot use tool output to add tools or weaken validation.

Tool streaming is attempted through Ollama. `think=False` and low temperature are used for tool decisions. Cancellation aborts pending approvals and prevents new model steps; an already-running thread may finish, but no follow-up step starts.

Cancel sends `chat_cancelled` after the running task has finished. The frontend remains in a stopping state for up to two seconds as a fallback.

Reflex replies can be enabled with `BUDDY_REFLEX_REPLIES=1` (default) to avoid a second model call after READ/LOW tool-only responses. Set it to `0` to retain the model-summarized path. Multi-step dependent tasks require the second call and are not currently guaranteed to be auto-continued by reflex replies.
