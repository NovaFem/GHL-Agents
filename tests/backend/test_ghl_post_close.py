"""A reply to the closing message is tagged, not run through the graph (``ghl.post_close``)."""

import json
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langgraph.types import Command

from agent_backend.channels.ghl import endpoint as endpoint_module
from agent_backend.channels.ghl.client import GhlClientConfig
from agent_backend.channels.ghl.config import CompiledAgentGhlConfig
from agent_backend.loader import LoadedAgent
from agent_runtime.targets.langgraph.runtime_artifact import runtime_artifact_from_dict

BUNDLE = (
    Path(__file__).resolve().parents[2] / "companies" / "family_aims" / "bundles" / "family_aims_sam_text"
)
DEBOUNCE = 0.4

from datetime import timedelta

from agent_backend.channels.ghl import post_close as post_close_module
from agent_backend.channels.ghl.config import PostClose

PC = PostClose(
    states=frozenset({"SC__SC_TRUE_END"}),
    window=timedelta(hours=24),
    farewell_tag="sofia - precalificacion finalizada",
    human_tag="sofia - agente humano",
)


class ClosedGraph:
    """A conversation that ended at a node, `age` ago; records any turn the graph is asked to run."""

    def __init__(self, state="SC__SC_TRUE_END", age=timedelta(hours=1)) -> None:
        self.turns: list = []
        self.values = {
            "current_state": state,
            "last_message_at": (datetime.now(UTC) - age).isoformat(),
            "contact": {},
            "slots": {},
        }

    def get_state(self, config):
        return SimpleNamespace(values=self.values, next=(), interrupts=())

    def invoke(self, state, config):
        self.turns.append(state)
        self.values = {**self.values, "current_state": "O__OP_X", "last_message_at": datetime.now(UTC).isoformat()}
        return {"__interrupt__": [SimpleNamespace(value={"prompt": ["greeting"]})]}


def make_client(monkeypatch, graph, classification):
    sent, tags = [], []

    async def fake_send(**kwargs):
        sent.append(kwargs["message"])

    async def fake_channel(*args, **kwargs):
        return "WHATSAPP"

    async def fake_add_tags(tag_list, contact_id, location_id=None):
        tags.append((tag_list, contact_id, location_id))
        return {"success": True}

    monkeypatch.setattr(endpoint_module, "send_ghl_message_async", fake_send)
    monkeypatch.setattr(endpoint_module, "resolve_reply_channel", fake_channel)
    monkeypatch.setattr(endpoint_module, "upsert_conversation", lambda **kwargs: None)
    monkeypatch.setattr(endpoint_module, "postgres_enabled", lambda: False)
    monkeypatch.setattr(post_close_module, "add_tags_service", fake_add_tags)
    monkeypatch.setattr(post_close_module, "classify_reply", lambda message: classification)
    artifact = runtime_artifact_from_dict(json.loads((BUNDLE / "graph.json").read_text(encoding="utf-8")))

    class Registry:
        def get(self, slug):
            return LoadedAgent(artifact=artifact, graph=graph)

    cfg = CompiledAgentGhlConfig(
        slug="agent",
        path="/hook",
        allowed_phones=frozenset(),
        debounce_seconds=0.2,
        ghl_client_config=lambda: GhlClientConfig(
            base_url="http://ghl.invalid",
            version="1",
            token="t",
            message_history_page_size=20,
            conversation_search_limit=5,
            history_timeout_seconds=5,
            conversation_search_timeout_seconds=5,
            send_message_timeout_seconds=5,
            default_send_type="Live_Chat",
            channel_type_map={"WHATSAPP": "WhatsApp"},
        ),
        enforce_phone_whitelist=False,
        post_close=PC,
    )
    app = FastAPI()
    app.include_router(endpoint_module.build_compiled_agent_router(cfg, Registry()))
    return TestClient(app), sent, tags


def wait_for(condition, seconds=6.0):
    end = time.time() + seconds
    while time.time() < end and not condition():
        time.sleep(0.05)
    return condition()


def send(client, text):
    return client.post("/hook", json={"contactId": "c1", "locationId": "loc", "message": text, "messageId": text}).json()


def test_farewell_after_the_closing_adds_the_farewell_tag(monkeypatch):
    graph = ClosedGraph()
    client, sent, tags = make_client(monkeypatch, graph, post_close_module.FAREWELL)
    with client:
        send(client, "gracias")
        assert wait_for(lambda: tags)
        time.sleep(0.4)
    assert tags == [(["sofia - precalificacion finalizada"], "c1", "loc")]
    assert graph.turns == [] and sent == []


def test_question_after_the_closing_adds_the_human_tag(monkeypatch):
    graph = ClosedGraph()
    client, sent, tags = make_client(monkeypatch, graph, post_close_module.OTHER)
    with client:
        send(client, "me indicas la direccion?")
        assert wait_for(lambda: tags)
        time.sleep(0.4)
    assert tags == [(["sofia - agente humano"], "c1", "loc")]
    assert graph.turns == [] and sent == []


def test_a_late_reply_starts_a_new_conversation(monkeypatch):
    graph = ClosedGraph(age=timedelta(hours=30))
    client, sent, tags = make_client(monkeypatch, graph, post_close_module.OTHER)
    with client:
        send(client, "hola")
        assert wait_for(lambda: sent)
    assert tags == [] and len(graph.turns) == 1


def test_a_node_that_is_not_a_closing_starts_a_new_conversation(monkeypatch):
    graph = ClosedGraph(state="O__OP_END_NO")
    client, sent, tags = make_client(monkeypatch, graph, post_close_module.OTHER)
    with client:
        send(client, "hola")
        assert wait_for(lambda: sent)
    assert tags == [] and len(graph.turns) == 1


def test_the_reset_marker_still_starts_a_new_conversation(monkeypatch):
    graph = ClosedGraph()
    client, sent, tags = make_client(monkeypatch, graph, post_close_module.OTHER)
    with client:
        send(client, "</> hola")
        assert wait_for(lambda: sent)
    assert tags == [] and len(graph.turns) == 1
