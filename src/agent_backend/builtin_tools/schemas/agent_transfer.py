"""Request and response of the agent-transfer mock tool."""

from pydantic import BaseModel


class AgentTransferRequest(BaseModel):
    """Agent the call should be transferred to."""

    agent_name: str


class AgentTransferResponse(BaseModel):
    """Acknowledgement of the transfer request."""

    success: bool
    agent_name: str
