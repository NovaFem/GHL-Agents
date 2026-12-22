"""Built-in tool: mock of the voice platform's agent transfer.

The real transfer is done by the voice platform; this only acknowledges the call so that
tests and the playground can walk through a flow that transfers.
"""

from fastapi import APIRouter

from agent_backend.builtin_tools.schemas.agent_transfer import AgentTransferRequest, AgentTransferResponse

router = APIRouter()


@router.post("/agent-transfer", response_model=AgentTransferResponse)
async def agent_transfer(req: AgentTransferRequest) -> AgentTransferResponse:
    """Acknowledges a transfer without doing anything."""
    return AgentTransferResponse(success=True, agent_name=req.agent_name)
