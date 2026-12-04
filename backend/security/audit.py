import json
import os
from datetime import datetime, timezone
from pathlib import Path


class AuditLog:
    def __init__(self, path: str | None = None) -> None:
        self.path = Path(path or Path(__file__).resolve().parents[1] / "data" / "audit.jsonl")
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def record(
        self,
        request_id: str,
        tool: str,
        args_summary: str,
        risk: str,
        decision: str,
        status: str,
    ) -> None:
        if self.path.exists() and self.path.stat().st_size >= 1024 * 1024:
            rotated = self.path.with_suffix(".1.jsonl")
            if rotated.exists():
                os.remove(rotated)
            os.replace(self.path, rotated)
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "request_id": request_id,
            "tool": tool,
            "args_summary": args_summary,
            "risk": risk,
            "decision": decision,
            "status": status,
        }
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=True) + "\n")
