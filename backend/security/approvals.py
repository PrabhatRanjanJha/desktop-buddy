import asyncio
import secrets
from dataclasses import dataclass


@dataclass
class PendingApproval:
    description: str
    future: asyncio.Future[bool]


class ApprovalManager:
    def __init__(self) -> None:
        self.pending: dict[str, PendingApproval] = {}

    def create(self, description: str) -> tuple[str, asyncio.Future[bool]]:
        call_id = secrets.token_urlsafe(24)
        future = asyncio.get_running_loop().create_future()
        self.pending[call_id] = PendingApproval(description, future)
        return call_id, future

    def respond(self, call_id: str, approved: bool) -> bool:
        pending = self.pending.get(call_id)
        if pending is None or pending.future.done():
            return False
        pending.future.set_result(approved)
        del self.pending[call_id]
        return True

    def deny_all(self) -> None:
        for pending in list(self.pending.values()):
            if not pending.future.done():
                pending.future.set_result(False)
        self.pending.clear()
