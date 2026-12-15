"""Chat retention: how long a conversation is kept and when the purge does nothing."""

import pytest

from agent_backend.persistence import postgres


def test_chat_retention_days_defaults_to_seven(monkeypatch):
    monkeypatch.delenv("CHAT_RETENTION_DAYS", raising=False)
    assert postgres.chat_retention_days() == 7


def test_chat_retention_days_reads_env_and_ignores_garbage(monkeypatch):
    monkeypatch.setenv("CHAT_RETENTION_DAYS", "30")
    assert postgres.chat_retention_days() == 30
    monkeypatch.setenv("CHAT_RETENTION_DAYS", "abc")
    assert postgres.chat_retention_days() == 7


def test_purge_expired_conversations_is_a_noop_without_postgres(monkeypatch):
    monkeypatch.setattr(postgres, "DATABASE_URL", "")
    assert postgres.purge_expired_conversations() == 0


def test_purge_expired_conversations_is_off_when_retention_is_zero(monkeypatch):
    monkeypatch.setattr(postgres, "DATABASE_URL", "postgresql://x")
    monkeypatch.setattr(postgres, "_pool", lambda: pytest.fail("must not touch the database"))
    assert postgres.purge_expired_conversations(0) == 0
