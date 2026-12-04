import os
from enum import Enum

from tools.registry import Risk


class Decision(str, Enum):
    ALLOW = "ALLOW"
    ASK = "ASK"
    DENY = "DENY"


def permission_decision(risk: Risk) -> Decision:
    if risk == Risk.CONFIRM:
        return Decision.ASK
    if risk == Risk.LOW and os.environ.get("BUDDY_ASK_BEFORE_LOW_RISK", "0") == "1":
        return Decision.ASK
    return Decision.ALLOW
