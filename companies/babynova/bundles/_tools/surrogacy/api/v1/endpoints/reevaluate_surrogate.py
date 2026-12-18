from fastapi import APIRouter

from ....schemas.surrogate_reevaluation import SurrogateReevaluationRequest, SurrogateReevaluationResponse
from ....services.reevaluation import reevaluate_surrogate

router = APIRouter()


@router.post("/reevaluate-surrogate", response_model=SurrogateReevaluationResponse)
async def reevaluate_surrogate_endpoint(req: SurrogateReevaluationRequest):
    """Reads a candidate from GHL, classifies her again and updates `eligibility_result` and `not_eligibility_reason`.

    Meant for a GHL workflow (webhook action) that runs after a person corrects her data. Use `dry_run` to see the
    result without saving it.
    """
    result = await reevaluate_surrogate(req.contact_id, req.location_id, voice=req.voice, dry_run=req.dry_run)
    return SurrogateReevaluationResponse(**result)
