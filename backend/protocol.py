"""Every message that can cross the WebSocket, defined once with Pydantic."""
from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field, TypeAdapter


# ---- Client -> server ----
class AuthMessage(BaseModel):
    type: Literal["auth"]
    token: str


class ChatMessage(BaseModel):
    type: Literal["chat"]
    id: str = Field(min_length=1, max_length=64)  # lets the client match replies to requests
    text: str = Field(min_length=1, max_length=4000)


class CancelMessage(BaseModel):
    type: Literal["cancel"]


ClientMessage = Annotated[Union[AuthMessage, ChatMessage, CancelMessage], Field(discriminator="type")]
client_message_adapter = TypeAdapter(ClientMessage)


# ---- Server -> client ----
class ReadyMessage(BaseModel):
    type: Literal["ready"] = "ready"
    version: str


class ChatChunk(BaseModel):
    type: Literal["chat_chunk"] = "chat_chunk"
    id: str
    text: str


class ChatDone(BaseModel):
    type: Literal["chat_done"] = "chat_done"
    id: str


class ErrorMessage(BaseModel):
    type: Literal["error"] = "error"
    message: str
    id: str | None = None