"""Desktop Buddy backend: a localhost-only, token-protected WebSocket server."""
import asyncio
import hmac
import logging
import os
import sys
import threading

import ollama
import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from ai.provider_factory import build_provider
from ai.prompts import SYSTEM_PROMPT
from ai.provider import LLMMessage, LLMProvider
from core.agent import Agent
from security.approvals import ApprovalManager
from security.audit import AuditLog
from tools.definitions import build_registry
from protocol import (
    AgentStateMessage,
    ApprovalRequestMessage,
    ApprovalResponseMessage,
    AuthMessage,
    CancelMessage,
    ChatChunk,
    ChatDone,
    ChatCancelledMessage,
    ChatMessage,
    ErrorMessage,
    ReadyMessage,
    ToolFinishedMessage,
    client_message_adapter,
)

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("buddy")

VERSION = "0.3.0"
HOST = "127.0.0.1"  # never 0.0.0.0: that would expose the agent to your network
PORT = int(os.environ.get("BUDDY_PORT", "8765"))
TOKEN = os.environ.get("BUDDY_TOKEN", "")
MODEL = os.environ.get("BUDDY_MODEL", "qwen3.5:2b")
ALLOWED_ORIGINS = {
    o for o in os.environ.get("BUDDY_ALLOWED_ORIGINS", "http://127.0.0.1:5173").split(",") if o
}
AUTH_TIMEOUT_S = 3.0
MAX_PROMPT_MESSAGES = 10  # how much recent history goes into each prompt (CPU: keep it short)
MAX_STORED_MESSAGES = 40

if len(TOKEN) < 16:
    raise RuntimeError("BUDDY_TOKEN is missing or too short. Refusing to start without authentication.")

provider: LLMProvider = build_provider(MODEL)
registry = build_registry()
approvals = ApprovalManager()
audit = AuditLog()

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


async def close_quietly(ws: WebSocket) -> None:
    try:
        await ws.close(code=1008)
    except Exception:
        pass


async def send_error(ws: WebSocket, message: str, request_id: str | None = None) -> None:
    try:
        await ws.send_text(ErrorMessage(message=message, id=request_id).model_dump_json())
    except Exception:
        pass  # the socket is already gone


async def warm_up() -> None:
    try:
        await provider.warm_up()
        log.info("Model %s is loaded and ready.", MODEL)
    except Exception as exc:
        log.warning("Model warm-up skipped: %s", exc)


async def run_chat(
    ws: WebSocket,
    history: list[LLMMessage],
    msg: ChatMessage,
    cancelled: asyncio.Event,
) -> None:
    """Run the tool-aware agent loop and stream its reply."""
    agent = Agent(
        provider,
        registry,
        approvals,
        audit,
        lambda message: ws.send_text(message.model_dump_json()),
    )
    try:
        await agent.run(msg.id, history, msg.text, cancelled)
    except asyncio.CancelledError:
        cancelled.set()
        approvals.deny_all()
        raise
    except ConnectionError:
        await send_error(ws, "Can't reach Ollama. Is the Ollama app running?", msg.id)
    except ollama.ResponseError as exc:
        await send_error(ws, "Ollama could not complete the model request.", msg.id)
        log.exception("Ollama model request failed")
    except Exception:
        log.exception("Chat generation failed")
        await send_error(ws, "The model request stopped unexpectedly. Please try again.", msg.id)
    finally:
        del history[:-MAX_STORED_MESSAGES]


async def run_dev_approval(ws: WebSocket, msg: ChatMessage, cancelled: asyncio.Event) -> None:
    call_id, future = approvals.create("debug_confirm_demo: harmless approval demo")
    await ws.send_text(AgentStateMessage(state="WAITING_APPROVAL").model_dump_json())
    await ws.send_text(ApprovalRequestMessage(
        id=msg.id,
        call_id=call_id,
        tool="debug_confirm_demo",
        description="debug_confirm_demo: harmless approval demo",
        expires_in_s=60,
    ).model_dump_json())
    try:
        approved = await asyncio.wait_for(future, timeout=60)
    except asyncio.TimeoutError:
        approved = False
    if cancelled.is_set():
        await ws.send_text(AgentStateMessage(state="IDLE").model_dump_json())
        return
    await ws.send_text(ToolFinishedMessage(
        id=msg.id,
        call_id=call_id,
        tool="debug_confirm_demo",
        status="SUCCEEDED" if approved else "DENIED",
        summary="Approval demo confirmed; no action taken." if approved else "Approval demo denied.",
    ).model_dump_json())
    await ws.send_text(ChatDone(id=msg.id).model_dump_json())


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    origin = ws.headers.get("origin")
    if origin is not None and origin not in ALLOWED_ORIGINS:
        await ws.close(code=1008)
        return

    await ws.accept()

    try:
        raw = await asyncio.wait_for(ws.receive_text(), timeout=AUTH_TIMEOUT_S)
        first = client_message_adapter.validate_json(raw)
    except (asyncio.TimeoutError, ValidationError, WebSocketDisconnect):
        await close_quietly(ws)
        return

    if not isinstance(first, AuthMessage) or not hmac.compare_digest(
        first.token.encode(), TOKEN.encode()
    ):
        await close_quietly(ws)
        return

    await ws.send_text(ReadyMessage(version=VERSION).model_dump_json())

    history: list[LLMMessage] = []
    chat_task: asyncio.Task | None = None
    cancelled = asyncio.Event()
    active_request_id: str | None = None
    warm_task = asyncio.create_task(warm_up())  # load the model while the user opens the chat

    try:
        while True:
            raw = await ws.receive_text()
            try:
                msg = client_message_adapter.validate_json(raw)
            except ValidationError:
                await send_error(ws, "Invalid message")
                continue

            if isinstance(msg, ChatMessage):
                if chat_task is not None and not chat_task.done():
                    await send_error(ws, "Still answering the previous message.", msg.id)
                    continue
                if msg.text.strip() == "/dev-approval" and os.environ.get("BUDDY_DEV_TOOLS") == "1":
                    active_request_id = msg.id
                    cancelled = asyncio.Event()
                    chat_task = asyncio.create_task(run_dev_approval(ws, msg, cancelled))
                    continue
                if msg.text.strip().startswith("/dev-approval"):
                    await send_error(ws, "Dev approval is not enabled.", msg.id)
                    continue
                cancelled = asyncio.Event()
                active_request_id = msg.id
                chat_task = asyncio.create_task(run_chat(ws, history, msg, cancelled))
            elif isinstance(msg, CancelMessage):
                if chat_task is not None and not chat_task.done():
                    cancelled.set()
                    approvals.deny_all()
                    chat_task.cancel()  # stops the model stream immediately
                    await asyncio.gather(chat_task, return_exceptions=True)
                if active_request_id is not None:
                    await ws.send_text(ChatCancelledMessage(id=active_request_id).model_dump_json())
                    active_request_id = None
            elif isinstance(msg, ApprovalResponseMessage):
                approvals.respond(msg.call_id, msg.approved)
    except WebSocketDisconnect:
        pass
    finally:
        cancelled.set()
        approvals.deny_all()
        for task in (chat_task, warm_task):
            if task is not None and not task.done():
                task.cancel()


def exit_when_stdin_closes() -> None:
    sys.stdin.buffer.read()
    os._exit(0)


if __name__ == "__main__":
    if os.environ.get("BUDDY_EXIT_WHEN_STDIN_CLOSES") == "1":
        threading.Thread(target=exit_when_stdin_closes, daemon=True).start()
    uvicorn.run(app, host=HOST, port=PORT, ws_max_size=64 * 1024, log_level="info")