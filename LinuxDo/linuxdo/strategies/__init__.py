"""Strategy modules for AI reply generation.

Currently exposes:
- `ReplyContextSelector` / `LatestNRepliesSelector`: decide which existing
  replies are shown to the AI as prompt context (B1).

Future strategies (selector for style analysis sub-sampling, etc.) will
live here rather than inside `ai_reply_generator`.
"""
