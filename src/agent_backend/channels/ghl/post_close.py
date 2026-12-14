"""What happens when a contact writes after the agent's closing message.

A conversation that reached a terminal node is finished: the next message used to start a new one, so a contact who
answered the closing message ("ok, gracias" or "¿cuál es la dirección?") got the greeting again. An agent can
instead name the terminal nodes that are a *closing* (``ghl.post_close`` in its ``agent.yaml``). A reply that arrives
at one of them, soon enough after it, is not run through the graph: it is classified, and the contact is tagged.

* a farewell or an acknowledgement (thanks, ok, "I will be there") -> the farewell tag;
* anything else (a question, a request, a change of plan) -> the human tag, so a person takes it from there.

The agent answers nothing in either case.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from starlette.concurrency import run_in_threadpool

from agent_backend.builtin_tools.services.ghl_tags import add_tags_service
from agent_backend.channels.ghl.config import PostClose
from agent_backend.llm import build_llm_client

FAREWELL = "farewell"
OTHER = "other"

_SCHEMA = {
    "type": "object",
    "properties": {"intent": {"type": "string", "enum": [FAREWELL, OTHER]}},
    "required": ["intent"],
    "additionalProperties": False,
}

_PROMPT = """A virtual assistant has just closed a WhatsApp conversation with a woman (a surrogacy candidate) with a \
final message: her appointment is booked, or the process cannot continue, or a polite goodbye. She answered. Classify \
her answer.

- "farewell": a goodbye, thanks, an acknowledgement or a statement that needs no answer ("ok", "gracias", "listo", \
"perfecto", "está bien", "ahí estaré", "iré el viernes con mis documentos", a thumbs-up, emojis).
- "other": anything that asks something or needs a person to act: a question (even a short one, such as the address \
or the time), a request, wanting to change or cancel the appointment, a complaint, a new topic, or anything unclear.

Her answer may be in any language. When in doubt, choose "other".

Her answer: {message!r}
"""


def classify_reply(message: str) -> str:
    """``farewell`` or ``other`` for a reply to a closing message; ``other`` when the model fails or the text is empty."""
    if not (message or "").strip():
        return OTHER
    try:
        answer = build_llm_client().extract_structured(_PROMPT.format(message=message.strip()), _SCHEMA)
    except Exception:
        logging.getLogger(__name__).warning("Could not classify the reply to a closing message.", exc_info=True)
        return OTHER
    return FAREWELL if answer.get("intent") == FAREWELL else OTHER


def applies(config: PostClose | None, values: dict[str, Any] | None, now: datetime | None = None) -> bool:
    """True when a thread sits at a closing node and its last message is still inside the window.

    Args:
        config: The agent's ``post_close`` settings, if any.
        values: The values of the thread's checkpoint.
        now: Injected for tests.
    """
    if config is None or not values or values.get("current_state") not in config.states:
        return False
    last = values.get("last_message_at")
    if not last:
        return False
    try:
        elapsed = (now or datetime.now(UTC)) - datetime.fromisoformat(last)
    except ValueError:
        return False
    return elapsed <= config.window


async def tag_reply(config: PostClose, message: str, contact_id: str, location_id: str | None, logger: logging.Logger) -> str:
    """Classifies the reply and adds the matching tag; returns the classification."""
    intent = await run_in_threadpool(classify_reply, message)
    tag = config.farewell_tag if intent == FAREWELL else config.human_tag
    result = await add_tags_service([tag], contact_id, location_id)
    if result.get("success"):
        logger.info("Reply to the closing message classified as %s: tag %r added.", intent, tag)
    else:
        logger.error("Reply to the closing message classified as %s but tag %r failed: %s", intent, tag, result.get("errors"))
    return intent
