import asyncio

import pytest
from ai.prompts import SYSTEM_PROMPT

from core.state_machine import AgentState, StateMachine


def test_state_machine():
    machine = StateMachine()
    assert machine.transition(AgentState.THINKING) == AgentState.THINKING
    assert machine.transition(AgentState.EXECUTING) == AgentState.EXECUTING
    assert machine.transition(AgentState.THINKING) == AgentState.THINKING
    assert machine.transition(AgentState.IDLE) == AgentState.IDLE


def test_illegal_transition():
    machine = StateMachine()
    with pytest.raises(ValueError):
        machine.transition(AgentState.EXECUTING)


def test_hardened_prompt_requirements():
    for phrase in (
        "wolf",
        "latest message",
        "write longer when asked",
        "tools only when clearly fitting",
        "NOT_VERIFIED",
        "open applications",
        "see the active window",
        "search files by name in downloads, documents and desktop",
        "search the web",
        "cannot delete, move, edit or send files",
        "shut down the PC",
    ):
        assert phrase.lower() in SYSTEM_PROMPT.lower()
