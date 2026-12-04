import os

from fastapi.testclient import TestClient

os.environ.setdefault("BUDDY_TOKEN", "test-token-1234567890")

import main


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
            websocket.send_json({"type": "auth", "token": os.environ["BUDDY_TOKEN"]})
            websocket.receive_json()
            websocket.send_json({"type": "chat", "id": "", "text": ""})
            message = websocket.receive_json()
            assert message["type"] == "error"
