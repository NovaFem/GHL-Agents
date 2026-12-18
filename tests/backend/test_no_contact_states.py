"""A contact who asked not to be contacted gets no closing message, and the agents declare where that happens."""

import asyncio
from pathlib import Path

import pytest

from agent_backend.app import _ghl_config, _terminal_state_ids
from agent_backend.bundle import discover_bundles
from agent_backend.channels.ghl import closing_sweep
from tests.backend.test_follow_up_sweep import _cfg

ROOT = Path(__file__).resolve().parents[2]
NO_IA_AGENTS = {
    "babynova_surrogate_questions_text": ("O__OP_END_STOP",),
    "babynova_surrogate_identification_text": ("O__OP_END_STOP", "I__ID_END_NOIA"),
    "babynova_surrogate_questions_confirmation": ("CF_END_NOIA",),
    "babynova_reception_text": ("NOIA_END",),
}


def _bundles():
    found = discover_bundles(ROOT / "companies" / "babynova" / "bundles")
    return {b.slug: b for b in (found.values() if isinstance(found, dict) else found)}


@pytest.mark.parametrize("slug,states", NO_IA_AGENTS.items())
def test_agents_declare_their_no_contact_states(slug, states):
    """Each text agent names the terminal nodes of the 'do not contact me' endings, and it exists in its graph."""
    bundle = _bundles()[slug]
    assert bundle.config.ghl.no_contact_states == states
    assert set(states) <= _terminal_state_ids(bundle)
    assert _ghl_config(bundle).no_contact_states == frozenset(states)


def test_closing_sweep_excludes_those_states(monkeypatch):
    """The sweep tells the database which states never get the closing message."""
    seen = {}

    def claim(slug, lookback, **kwargs):
        seen.update(kwargs)
        return []

    monkeypatch.setattr(closing_sweep, "claim_conversations_needing_closing_message", claim)
    cfg = _cfg([])
    object.__setattr__(cfg, "no_contact_states", frozenset({"NOIA_END"}))
    assert asyncio.run(closing_sweep.run_closing_sweep_once(cfg)) == 0
    assert seen == {"excluded_states": frozenset({"NOIA_END"})}
