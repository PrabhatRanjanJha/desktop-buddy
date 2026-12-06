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

class ApprovalResponseMessage(BaseModel):
    type: Literal["approval_response"]
    call_id: str = Field(min_length=1, max_length=128)
    approved: bool


ClientMessage = Annotated[Union[AuthMessage, ChatMessage, CancelMessage, ApprovalResponseMessage], Field(discriminator="type")]
client_message_adapter = TypeAdapter(ClientMessage)


# ---- Server -> client ----
class ReadyMessage(BaseModel):
    type: Literal["ready"] = "ready"
    version: str


class ChatChunk(BaseModel):
    type: Literal["chat_chunk"] = "chat_chunk"
    id: str
    segment_id: str
    text: str


class TextDiscardMessage(BaseModel):
    type: Literal["text_discard"] = "text_discard"
    id: str
    segment_id: str


class ChatDone(BaseModel):
    type: Literal["chat_done"] = "chat_done"
    id: str

class ChatCancelledMessage(BaseModel):
    type: Literal["chat_cancelled"] = "chat_cancelled"
    id: str


class ErrorMessage(BaseModel):
    type: Literal["error"] = "error"
    message: str
    id: str | None = None


class AgentStateMessage(BaseModel):
    type: Literal["agent_state"] = "agent_state"
    state: str


class ToolStartedMessage(BaseModel):
    type: Literal["tool_started"] = "tool_started"
    id: str
    call_id: str
    tool: str
    summary: str


class ToolFinishedMessage(BaseModel):
    type: Literal["tool_finished"] = "tool_finished"
    id: str
    call_id: str
    tool: str
    status: str
    summary: str


class ApprovalRequestMessage(BaseModel):
    type: Literal["approval_request"] = "approval_request"
    id: str
    call_id: str
    tool: str
    description: str
    expires_in_s: int