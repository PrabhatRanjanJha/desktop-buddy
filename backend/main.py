"""Desktop Buddy backend: a localhost-only, token-protected WebSocket server."""
import asyncio
import hmac
import os
import sys
import threading

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from protocol import (
    AuthMessage,
    ChatMessage,
    ChatReply,
    ErrorMessage,
    ReadyMessage,
    client_message_adapter,
)

VERSION = "0.1.0"
HOST = "127.0.0.1"  # never 0.0.0.0: that would expose the agent to your network
PORT = int(os.environ.get("BUDDY_PORT", "8765"))
TOKEN = os.environ.get("BUDDY_TOKEN", "")
ALLOWED_ORIGINS = {
    o for o in os.environ.get("BUDDY_ALLOWED_ORIGINS", "http://127.0.0.1:5173").split(",") if o
}
AUTH_TIMEOUT_S = 3.0

# Checked at import time on purpose: even `uvicorn main:app` can't start without a token.
if len(TOKEN) < 16:
    raise RuntimeError("BUDDY_TOKEN is missing or too short. Refusing to start without authentication.")

# No /docs or /openapi.json: less surface for something that controls your PC.
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


async def close_quietly(ws: WebSocket) -> None:
    try:
        await ws.close(code=1008)  # 1008 = policy violation
    except Exception:
        pass  # already closed


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    # 1) Origin check BEFORE accepting. Non-browser clients send no Origin header.
    origin = ws.headers.get("origin")
    if origin is not None and origin not in ALLOWED_ORIGINS:
        await ws.close(code=1008)
        return

    await ws.accept()

    # 2) The first message must be a valid auth message, and it must arrive quickly.
    try:
        raw = await asyncio.wait_for(ws.receive_text(), timeout=AUTH_TIMEOUT_S)
        first = client_message_adapter.validate_json(raw)
    except (asyncio.TimeoutError, ValidationError, WebSocketDisconnect):
        await close_quietly(ws)
        return

    # compare_digest takes the same time however many characters match,
    # so response timing can't be used to guess the token.
    if not isinstance(first, AuthMessage) or not hmac.compare_digest(
        first.token.encode(), TOKEN.encode()
    ):
        await close_quietly(ws)
        return

    await ws.send_text(ReadyMessage(version=VERSION).model_dump_json())

    # 3) Normal message loop.
    try:
        while True:
            raw = await ws.receive_text()
            try:
                msg = client_message_adapter.validate_json(raw)
            except ValidationError:
                await ws.send_text(ErrorMessage(message="Invalid message").model_dump_json())
                continue

            if isinstance(msg, ChatMessage):
                reply = ChatReply(text=f"(echo from backend) {msg.text}")
                await ws.send_text(reply.model_dump_json())
    except WebSocketDisconnect:
        pass


def exit_when_stdin_closes() -> None:
    """Electron keeps our stdin pipe open. If Electron dies, the pipe closes,
    read() returns, and we exit, so no orphaned backend keeps the port."""
    sys.stdin.buffer.read()
    os._exit(0)


if __name__ == "__main__":
    if os.environ.get("BUDDY_EXIT_WHEN_STDIN_CLOSES") == "1":
        threading.Thread(target=exit_when_stdin_closes, daemon=True).start()
    uvicorn.run(app, host=HOST, port=PORT, ws_max_size=64 * 1024, log_level="info")