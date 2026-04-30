from __future__ import annotations

import json

from linuxdo.ai_reply_trace_logger import AIReplyTraceLogger


def test_trace_logger_writes_review_and_generation_jsonl(tmp_path):
    logger = AIReplyTraceLogger(base_dir=tmp_path, session_id="trace-test")

    review_path = logger.log_review(
        {
            "event": "ai_reply_review",
            "topic": {"topic_id": 42, "title": "抽奖帖"},
            "outcome": "passed",
        }
    )
    generation_path = logger.log_generation(
        {
            "event": "ai_reply_generation",
            "topic": {"topic_id": 42, "title": "抽奖帖"},
            "outcome": "generated",
            "prompt": "hello",
        }
    )

    assert review_path is not None and review_path.exists()
    assert generation_path is not None and generation_path.exists()

    review_entry = json.loads(review_path.read_text(encoding="utf-8").splitlines()[0])
    generation_entry = json.loads(generation_path.read_text(encoding="utf-8").splitlines()[0])

    assert review_entry["session_id"] == "trace-test"
    assert review_entry["topic"]["topic_id"] == 42
    assert generation_entry["session_id"] == "trace-test"
    assert generation_entry["outcome"] == "generated"
