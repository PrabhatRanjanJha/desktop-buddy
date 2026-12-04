from enum import Enum


class AgentState(str, Enum):
    IDLE = "IDLE"
    THINKING = "THINKING"
    EXECUTING = "EXECUTING"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    ERROR = "ERROR"


class StateMachine:
    _allowed = {
        AgentState.IDLE: {AgentState.THINKING, AgentState.ERROR},
        AgentState.THINKING: {AgentState.EXECUTING, AgentState.WAITING_APPROVAL, AgentState.IDLE, AgentState.ERROR},
        AgentState.EXECUTING: {AgentState.THINKING, AgentState.IDLE, AgentState.ERROR},
        AgentState.WAITING_APPROVAL: {AgentState.EXECUTING, AgentState.THINKING, AgentState.IDLE, AgentState.ERROR},
        AgentState.ERROR: {AgentState.IDLE},
    }

    def __init__(self) -> None:
        self.state = AgentState.IDLE

    def transition(self, new_state: AgentState) -> AgentState:
        if new_state not in self._allowed[self.state]:
            raise ValueError(f"Illegal agent transition: {self.state.value} -> {new_state.value}")
        self.state = new_state
        return self.state
