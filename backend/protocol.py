"""Every message that can cross the WebSocket, defined once with Pydantic.

Pydantic validates incoming JSON for us: a missing field, a wrong type or an
unknown message type is rejected before any of our logic runs.
"""
from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field, TypeAdapter


# ---- Client -> server ----
class AuthMessage(BaseModel):
    type: Literal["auth"]
    token: str


class ChatMessage(BaseModel):
    type: Literal["chat"]
    text: str = Field(min_length=1, max_length=4000)


# "discriminator" means: look at the `type` field to pick the right model.
ClientMessage = Annotated[Union[AuthMessage, ChatMessage], Field(discriminator="type")]
client_message_adapter = TypeAdapter(ClientMessage)


# ---- Server -> client ----
class ReadyMessage(BaseModel):
    type: Literal["ready"] = "ready"
    version: str


class ChatReply(BaseModel):
    type: Literal["chat_reply"] = "chat_reply"
    text: str


class ErrorMessage(BaseModel):
    type: Literal["error"] = "error"
    message: str