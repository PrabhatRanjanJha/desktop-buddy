import os
from fastapi.testclient import TestClient

os.environ.setdefault("BUDDY_TOKEN", "test-token-1234567890")

import main
from ai.provider import ToolCallRequest
from security.approvals import ApprovalManager
from security.audit import AuditLog
from tools.definitions import GetActiveWindowArgs
from tools.registry import Risk, Tool, ToolRegistry
from tools.results import ToolResult


class ConfirmProvider:
    async def warm_up(self):
        return None

    async def stream_chat(self, messages):
        yield ""

    async def stream_agent_events(self, messages, tools):
        yield ToolCallRequest("confirm-call", "confirm_test", {})


async def no_op_warm_up():
    return None


def authenticate(websocket):
    websocket.send_json({"type": "auth", "token": os.environ["BUDDY_TOKEN"]})
    assert websocket.receive_json()["type"] == "ready"


def test_wrong_token_closes():
    with TestClient(main.app) as client:
        with client.websocket_connect("/ws", headers={"Origin": "http://127.0.0.1:5173"}) as websocket:
            websocket.send_json({"type": "auth", "token": "wrong-token-123456"})


def test_bad_origin_rejected():
    with TestClient(main.app) as client:
        try:
            with client.websocket_connect("/ws", headers={"Origin": "https://evil.example"}) as websocket:
                websocket.receive()
            raise AssertionError("bad origin was not rejected")
        except Exception as exc:
            assert exc.__class__.__name__ in {"WebSocketDisconnect", "WebSocketDenialResponse"}


def test_invalid_message_returns_error():
    with TestClient(main.app) as client:
        with client.websocket_connect("/ws", headers={"Origin": "http://127.0.0.1:5173"}) as websocket:
            authenticate(websocket)
            websocket.send_json({"type": "chat", "id": "", "text": ""})
            message = websocket.receive_json()
            assert message["type"] == "error"


def test_cancel_dismisses_dev_approval_and_acknowledges(monkeypatch):
    monkeypatch.setenv("BUDDY_DEV_TOOLS", "1")
    monkeypatch.setattr(main, "approvals", ApprovalManager())
    monkeypatch.setattr(main, "warm_up", no_op_warm_up)
    with TestClient(main.app) as client:
        with client.websocket_connect("/ws", headers={"Origin": "http://127.0.0.1:5173"}) as websocket:
            authenticate(websocket)
            websocket.send_json({"type": "chat", "id": "dev-cancel", "text": "/dev-approval"})
            messages = []
            while not any(message["type"] == "approval_request" for message in messages):
                messages.append(websocket.receive_json())
            websocket.send_json({"type": "cancel"})
            while not any(message["type"] == "chat_cancelled" for message in messages):
                messages.append(websocket.receive_json())
            assert any(message.get("state") == "IDLE" for message in messages)
            assert not any(message["type"] == "tool_finished" for message in messages)


def test_cancel_during_confirm_tool_denies_and_acknowledges(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "approvals", ApprovalManager())
    monkeypatch.setattr(main, "warm_up", no_op_warm_up)
    monkeypatch.setattr(main, "provider", ConfirmProvider())
    executed = []
    registry = ToolRegistry()
    registry.register(Tool(
        "confirm_test",
        "test confirm action",
        Risk.CONFIRM,
        GetActiveWindowArgs,
        lambda args: executed.append(True) or ToolResult(status="SUCCEEDED", message="done"),
    ))
    monkeypatch.setattr(main, "registry", registry)
    monkeypatch.setattr(main, "audit", AuditLog(str(tmp_path / "audit.jsonl")))
    with TestClient(main.app) as client:
        with client.websocket_connect("/ws", headers={"Origin": "http://127.0.0.1:5173"}) as websocket:
            authenticate(websocket)
            websocket.send_json({"type": "chat", "id": "confirm-cancel", "text": "do it"})
            messages = []
            while not any(message["type"] == "approval_request" for message in messages):
                messages.append(websocket.receive_json())
            websocket.send_json({"type": "cancel"})
            while not any(message["type"] == "chat_cancelled" for message in messages):
                messages.append(websocket.receive_json())
    finished = next(message for message in messages if message["type"] == "tool_finished")
    assert finished["status"] == "DENIED"
    assert any(message.get("state") == "IDLE" for message in messages)
    assert not executed
