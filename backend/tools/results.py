from typing import Literal

from pydantic import BaseModel


Status = Literal["SUCCEEDED", "FAILED", "NOT_VERIFIED", "DENIED", "INVALID"]


class ToolResult(BaseModel):
    status: Status
    message: str
    data: dict | None = None
