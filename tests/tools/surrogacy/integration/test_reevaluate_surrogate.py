"""POST /reevaluate-surrogate: the classification is run again from the data the contact has in GHL."""

import pytest
from fastapi.testclient import TestClient

from surrogacy.services import reevaluation
from tests.tools.apps import surrogacy_app as app

client = TestClient(app)

URL = "/api/v1/reevaluate-surrogate"

COMPLETE = {
    "surrogate_age": "28",
    "city_residence": "Bogota",
    "nationality": "COL",
    "children_count": "2",
    "last_birth_date": "2020-01-15",
    "csections_count": "1",
    "abortions_history": "no",
    "preeclampsia_history": "no",
    "bmi": "22.5",
    "document_type": "cedula_ciudadania",
    "eps_active_affiliation": "yes",
    "uses_drugs": "no",
    "time_availability": "si",
}


@pytest.fixture
def ghl(monkeypatch):
    """A fake GHL: the contact the test sets, and a record of what was written."""
    state = {"custom_fields": dict(COMPLETE), "written": [], "read_ok": True, "write_ok": True}

    async def fake_get(contact_id, location_id=None):
        if not state["read_ok"]:
            return {"success": False, "errors": "GHL returned no contact"}
        return {"success": True, "contact_id": contact_id, "custom_fields": state["custom_fields"], "tags": []}

    async def fake_update(contact_id, location_id=None, fields=None, custom_fields=None):
        if not state["write_ok"]:
            return {"success": False, "errors": "boom"}
        state["written"].append((contact_id, location_id, custom_fields))
        return {"success": True}

    monkeypatch.setattr(reevaluation, "get_contact_service", fake_get)
    monkeypatch.setattr(reevaluation, "update_contact_service", fake_update)
    return state


def _post(**extra):
    return client.post(URL, json={"contact_id": "c1", "location_id": "loc1", **extra}).json()


def test_complete_candidate_is_approved_and_saved(ghl):
    """A candidate without evaluation yet is approved and the two fields are written."""
    body = _post()
    assert body["success"] and body["eligibility_result"] == "approved" and body["saved"] and body["changed"]
    assert ghl["written"] == [("c1", "loc1", {"eligibility_result": "approved", "not_eligibility_reason": "no_reason"})]


def test_corrected_data_changes_a_rejection(ghl):
    """After a person fixes the data the rejection becomes an approval."""
    ghl["custom_fields"].update({"eligibility_result": "rejected", "not_eligibility_reason": "bmi", "bmi": "22.5"})
    body = _post()
    assert body["previous_eligibility_result"] == "rejected" and body["previous_not_eligibility_reason"] == "bmi"
    assert body["eligibility_result"] == "approved" and body["saved"]


def test_unchanged_evaluation_is_not_written(ghl):
    """The same result is not saved again."""
    ghl["custom_fields"].update({"eligibility_result": "approved", "not_eligibility_reason": "no_reason"})
    body = _post()
    assert body["success"] and not body["changed"] and not body["saved"]
    assert ghl["written"] == []


def test_dry_run_saves_nothing(ghl):
    """dry_run returns the new values and the old ones without writing."""
    body = _post(dry_run=True)
    assert body["eligibility_result"] == "approved" and body["changed"] and not body["saved"] and body["dry_run"]
    assert ghl["written"] == []


def test_rejection_is_saved_with_its_reason(ghl):
    """Three C-sections are rejected and the reason is the one the agent saves."""
    ghl["custom_fields"]["csections_count"] = "3"
    body = _post()
    assert body["eligibility_result"] == "rejected"
    assert ghl["written"][0][2] == {"eligibility_result": "rejected", "not_eligibility_reason": "c_sections"}


def test_missing_data_is_saved_without_the_field_name(ghl):
    """'missing_data (bmi)' is saved as 'missing_data', as the agent does; the response keeps the detail."""
    del ghl["custom_fields"]["bmi"]
    body = _post()
    assert body["eligibility_result"] == "inconclusive" and body["not_eligibility_reason"] == "missing_data (bmi)"
    assert ghl["written"][0][2] == {"eligibility_result": "inconclusive", "not_eligibility_reason": "missing_data"}


def test_text_without_document_is_inconclusive_and_voice_is_not(ghl):
    """Without document and EPS a text candidate is inconclusive; a voice one is pre-approved."""
    for key in ("document_type", "eps_active_affiliation"):
        del ghl["custom_fields"][key]
    assert _post(dry_run=True)["eligibility_result"] == "inconclusive"
    assert _post(dry_run=True, voice=True)["eligibility_result"] == "pre-approved"


def test_contact_without_prequalification_data_is_not_evaluated(ghl):
    """A contact that never answered is left alone, not marked inconclusive."""
    ghl["custom_fields"] = {"eligibility_result": "pending"}
    body = _post()
    assert not body["success"] and "nothing to evaluate" in body["errors"]
    assert ghl["written"] == []


def test_unreadable_contact_is_an_error(ghl):
    """A contact GHL does not return is reported, not guessed."""
    ghl["read_ok"] = False
    assert _post()["success"] is False


def test_write_failure_is_reported(ghl):
    """If GHL refuses the update the response says so and does not claim it was saved."""
    ghl["write_ok"] = False
    body = _post()
    assert body["success"] is False and body["saved"] is False and body["errors"] == "boom"
