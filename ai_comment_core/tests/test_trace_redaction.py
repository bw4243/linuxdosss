"""Tests for AI reply trace log redaction (P0 R2).

Covers:
- Default redaction removes sensitive fields
- AI_REPLY_TRACE_FULL=1 preserves full payloads
- Nested sensitive keys are redacted recursively
- Reply-list summarization (count + non-content metadata)
- Non-sensitive operational fields are preserved
- Redaction errors fail closed to minimal form
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

import pytest

from ai_comment_core.ai_reply_trace_logger import (
    AIReplyTraceLogger,
    _apply_redaction,
    _redact_string,
    _redact_replies_list,
    _SENSITIVE_KEYS,
)


class TestRedactString:
    """Unit tests for _redact_string helper."""

    def test_short_string(self):
        result = _redact_string("hello")
        assert result["_redacted"] is True
        assert result["length"] == 5
        assert result["preview"] == "hello"
        assert len(result["sha256_prefix"]) == 8

    def test_long_string_truncated_preview(self):
        long_text = "x" * 200
        result = _redact_string(long_text)
        assert result["_redacted"] is True
        assert result["length"] == 200
        assert result["preview"] == "x" * 80 + "..."
        assert len(result["sha256_prefix"]) == 8

    def test_empty_string(self):
        result = _redact_string("")
        assert result["_redacted"] is True
        assert result["length"] == 0


class TestRedactRepliesList:
    """Unit tests for _redact_replies_list helper."""

    def test_summarizes_count(self):
        replies = [
            {"user_id": 1, "username": "alice", "content": "secret text"},
            {"user_id": 2, "username": "bob", "content": "another secret"},
        ]
        result = _redact_replies_list(replies)
        assert result["_redacted"] is True
        assert result["count"] == 2

    def test_removes_content_from_items(self):
        replies = [{
            "user_id": 1,
            "username": "alice",
            "content": "secret",
            "email": "alice@example.test",
            "display_name": "Alice A.",
        }]
        result = _redact_replies_list(replies)
        items = result["items_meta"]
        assert len(items) == 1
        assert "content" not in items[0]
        assert "username" not in items[0]
        assert "email" not in items[0]
        assert "display_name" not in items[0]
        assert "username_hash" in items[0]
        assert items[0]["user_id"] == 1

    def test_empty_list(self):
        result = _redact_replies_list([])
        assert result["_redacted"] is True
        assert result["count"] == 0
        assert result["items_meta"] == []


class TestApplyRedaction:
    """Tests for recursive _apply_redaction."""

    def test_top_level_sensitive_keys_redacted(self):
        data = {
            "timestamp": "2026-01-01T00:00:00Z",
            "content": "full topic text here",
            "prompt": "system prompt text",
            "topic_id": 123,
        }
        result = _apply_redaction(data)
        assert result["timestamp"] == "2026-01-01T00:00:00Z"
        assert result["topic_id"] == 123
        assert result["content"]["_redacted"] is True
        assert result["prompt"]["_redacted"] is True

    def test_nested_sensitive_keys_redacted(self):
        data = {
            "topic": {
                "topic_id": 42,
                "title": "lottery post",
                "content": "full body text",
            },
            "generation": {
                "raw_reply": "AI generated text",
                "cleaned_reply": "cleaned text",
                "final_reply": "final text",
            },
        }
        result = _apply_redaction(data)
        assert result["topic"]["topic_id"] == 42
        assert result["topic"]["title"] == "lottery post"
        assert result["topic"]["content"]["_redacted"] is True
        assert result["generation"]["raw_reply"]["_redacted"] is True
        assert result["generation"]["cleaned_reply"]["_redacted"] is True
        assert result["generation"]["final_reply"]["_redacted"] is True

    def test_replies_list_summarized(self):
        data = {
            "prompt_context": {
                "requested_context_replies": 5,
                "replies": [
                    {"user_id": 1, "username": "u1", "content": "reply text"},
                    {"user_id": 2, "username": "u2", "content": "another reply"},
                ],
            }
        }
        result = _apply_redaction(data)
        replies_summary = result["prompt_context"]["replies"]
        assert replies_summary["_redacted"] is True
        assert replies_summary["count"] == 2
        assert result["prompt_context"]["requested_context_replies"] == 5

    def test_non_sensitive_fields_preserved(self):
        data = {
            "timestamp": "2026-01-01T00:00:00Z",
            "session_id": "abc123",
            "topic_id": 99,
            "outcome": "generated",
            "failure_reason": "",
            "model": {"backend": "gemini", "model_name": "gemini-pro"},
        }
        result = _apply_redaction(data)
        assert result == data  # Nothing should be redacted

    def test_empty_sensitive_values_not_redacted(self):
        """Empty/falsy sensitive values should not be redacted (no useful info)."""
        data = {"content": "", "prompt": None, "raw_reply": ""}
        result = _apply_redaction(data)
        # Empty string is falsy → not redacted
        assert result["content"] == ""
        assert result["prompt"] is None
        assert result["raw_reply"] == ""

    def test_prompt_template_redacted(self):
        data = {"prompt_template": "You are a forum user...{title}...{content}"}
        result = _apply_redaction(data)
        assert result["prompt_template"]["_redacted"] is True

    def test_requirements_text_redacted(self):
        data = {"requirements_text": "Must include keyword XYZ"}
        result = _apply_redaction(data)
        assert result["requirements_text"]["_redacted"] is True


class TestTraceLoggerRedaction:
    """Integration tests for AIReplyTraceLogger with redaction."""

    def test_default_mode_redacts_sensitive_fields(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            logger = AIReplyTraceLogger(base_dir=tmpdir, trace_full=False)
            payload = {
                "event": "ai_reply_generation",
                "outcome": "generated",
                "topic": {
                    "topic_id": 42,
                    "title": "lottery",
                    "content": "full body text that should be redacted",
                },
                "prompt": "system prompt that should be redacted",
                "raw_reply": "raw AI output",
                "final_reply": "final cleaned output",
            }
            path = logger.log_generation(payload)
            assert path is not None

            with open(path, "r", encoding="utf-8") as f:
                line = f.readline()
            event = json.loads(line)

            # Non-sensitive preserved
            assert event["event"] == "ai_reply_generation"
            assert event["outcome"] == "generated"
            assert event["topic"]["topic_id"] == 42
            assert event["topic"]["title"] == "lottery"

            # Sensitive redacted
            assert event["topic"]["content"]["_redacted"] is True
            assert event["prompt"]["_redacted"] is True
            assert event["raw_reply"]["_redacted"] is True
            assert event["final_reply"]["_redacted"] is True

    def test_full_trace_mode_preserves_everything(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            logger = AIReplyTraceLogger(base_dir=tmpdir, trace_full=True)
            payload = {
                "event": "ai_reply_generation",
                "outcome": "generated",
                "prompt": "full prompt text",
                "raw_reply": "full raw reply",
                "content": "full content",
            }
            path = logger.log_generation(payload)
            assert path is not None

            with open(path, "r", encoding="utf-8") as f:
                line = f.readline()
            event = json.loads(line)

            # Everything preserved in full mode
            assert event["prompt"] == "full prompt text"
            assert event["raw_reply"] == "full raw reply"
            assert event["content"] == "full content"

    def test_trace_full_env_var(self):
        """AI_REPLY_TRACE_FULL=1 enables full trace."""
        with tempfile.TemporaryDirectory() as tmpdir:
            with pytest.MonkeyPatch.context() as mp:
                mp.setenv("AI_REPLY_TRACE_FULL", "1")
                logger = AIReplyTraceLogger(base_dir=tmpdir)
                assert logger._trace_full is True

    def test_trace_full_env_var_disabled(self):
        """AI_REPLY_TRACE_FULL unset → redaction enabled."""
        with tempfile.TemporaryDirectory() as tmpdir:
            with pytest.MonkeyPatch.context() as mp:
                mp.delenv("AI_REPLY_TRACE_FULL", raising=False)
                logger = AIReplyTraceLogger(base_dir=tmpdir)
                assert logger._trace_full is False

    def test_redaction_error_fails_closed(self):
        """If redaction itself raises, write minimal event (fail closed)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            logger = AIReplyTraceLogger(base_dir=tmpdir, trace_full=False)

            # Inject a payload that will cause _apply_redaction to fail
            # by monkeypatching the function
            import ai_comment_core.ai_reply_trace_logger as trace_mod
            original = trace_mod._apply_redaction

            def _broken_redaction(data):
                raise RuntimeError("simulated redaction failure")

            trace_mod._apply_redaction = _broken_redaction
            try:
                payload = {
                    "event": "test_event",
                    "content": "sensitive data",
                }
                path = logger.log_generation(payload)
                assert path is not None

                with open(path, "r", encoding="utf-8") as f:
                    line = f.readline()
                event = json.loads(line)

                # Should have minimal event, not the full payload
                assert event["_redaction_error"] is True
                assert event["event"] == "test_event"
                assert "content" not in event
            finally:
                trace_mod._apply_redaction = original
