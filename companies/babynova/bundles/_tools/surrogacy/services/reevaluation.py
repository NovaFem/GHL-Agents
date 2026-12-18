"""Re-runs the surrogate classification of a contact from the data it already has in GoHighLevel."""

import logging
from typing import Any

from agent_backend.builtin_tools.services.ghl_contacts import get_contact_service, update_contact_service

from .surrogate_classifier import classify_surrogate_detailed, eligibility_fields

logger = logging.getLogger(__name__)

CLASSIFIER_FIELDS: dict[str, str] = {
    "age": "surrogate_age",
    "city": "city_residence",
    "nationality": "nationality",
    "number_of_children": "children_count",
    "last_birth_date": "last_birth_date",
    "birth_type": "birth_type",
    "number_of_c_sections": "csections_count",
    "abortions": "abortions_history",
    "preeclampsia": "preeclampsia_history",
    "bmi": "bmi",
    "document_type": "document_type",
    "eps_active_affiliation": "eps_active_affiliation",
    "drug_use": "uses_drugs",
    "availability": "time_availability",
}
"""The input of the classifier -> the custom field of GHL where the agent saved it."""

RESULT_FIELD = "eligibility_result"
REASON_FIELD = "not_eligibility_reason"


def build_classifier_input(custom_fields: dict[str, Any], voice: bool) -> dict[str, Any]:
    """Builds the classifier input from the custom fields of a contact; what is missing stays ``None``."""
    data = {key: custom_fields.get(field) for key, field in CLASSIFIER_FIELDS.items()}
    data["voice"] = "si" if voice else None
    return data


def _plain(value: Any) -> str | None:
    """A custom field value as plain text, or None when it has none."""
    if isinstance(value, list):
        value = ", ".join(str(item) for item in value)
    text = str(value).strip() if value is not None else ""
    return text or None


async def reevaluate_surrogate(
    contact_id: str, location_id: str | None = None, voice: bool = False, dry_run: bool = False
) -> dict[str, Any]:
    """Reads the contact, classifies it again and saves ``eligibility_result`` and ``not_eligibility_reason``.

    Only those two fields are written: tags, appointments and messages are never touched. Nothing is written when
    the contact has none of the data the classification needs (she never took the pre-qualification) or when the
    values did not change. The log keeps the contact id and the two evaluation values, never her health data.

    Returns:
        A dict shaped like ``SurrogateReevaluationResponse``. It never raises.
    """
    contact = await get_contact_service(contact_id, location_id)
    if not contact.get("success"):
        return {"success": False, "contact_id": contact_id, "errors": contact.get("errors") or "Could not read the contact"}

    custom = {name: _plain(value) for name, value in (contact.get("custom_fields") or {}).items()}
    data = build_classifier_input(custom, voice)
    if not any(data[key] for key in CLASSIFIER_FIELDS):
        return {
            "success": False,
            "contact_id": contact_id,
            "errors": "The contact has none of the pre-qualification data: nothing to evaluate",
        }

    result, missing_field = classify_surrogate_detailed(data)
    eligibility_result, reason = eligibility_fields(result, missing_field)
    reason_saved = reason.partition(" (")[0]  # 'missing_data (bmi)' is saved as 'missing_data', as the agent does

    previous_result = custom.get(RESULT_FIELD)
    previous_reason = custom.get(REASON_FIELD)
    changed = (previous_result, previous_reason) != (eligibility_result, reason_saved)
    response: dict[str, Any] = {
        "success": True,
        "contact_id": contact_id,
        "result": result,
        "eligibility_result": eligibility_result,
        "not_eligibility_reason": reason,
        "previous_eligibility_result": previous_result,
        "previous_not_eligibility_reason": previous_reason,
        "changed": changed,
        "saved": False,
        "dry_run": dry_run,
    }
    if dry_run or not changed:
        return response

    saved = await update_contact_service(
        contact_id,
        location_id,
        custom_fields={RESULT_FIELD: eligibility_result, REASON_FIELD: reason_saved},
    )
    if not saved.get("success"):
        return {**response, "success": False, "errors": saved.get("errors") or "Could not save the evaluation"}
    logger.info(
        "[reevaluate] contact %s: %s/%s -> %s/%s",
        contact_id, previous_result, previous_reason, eligibility_result, reason_saved,
    )
    return {**response, "saved": True}
