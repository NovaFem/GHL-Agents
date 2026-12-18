from pydantic import BaseModel, Field


class SurrogateReevaluationRequest(BaseModel):
    contact_id: str = Field(description="GHL id of the candidate's contact.")
    location_id: str | None = Field(default=None, description="GHL location (sub-account) of the contact.")
    voice: bool = Field(
        default=False,
        description=(
            "True when the candidate answered by voice call: the document and the EPS are not evaluated. "
            "False (default) evaluates everything, so a missing document or EPS gives 'inconclusive'."
        ),
    )
    dry_run: bool = Field(
        default=False,
        description="True returns what would be saved without saving it.",
    )


class SurrogateReevaluationResponse(BaseModel):
    success: bool
    contact_id: str | None = None
    result: str | None = Field(default=None, description="Label of the classification, as surrogate-classification gives it.")
    eligibility_result: str | None = None
    not_eligibility_reason: str | None = None
    previous_eligibility_result: str | None = Field(default=None, description="What the contact had before.")
    previous_not_eligibility_reason: str | None = None
    changed: bool = Field(default=False, description="True when the evaluation fields differ from what the contact had.")
    saved: bool = Field(default=False, description="True when the new values were written to GHL.")
    dry_run: bool = False
    errors: str | None = None
