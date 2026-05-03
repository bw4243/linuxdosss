"""content_watch — GUI-native content monitoring (sprint v8.6+).

Read-only forum watch: scan sources via ai_comment_core/api_scraper
(API-first), apply rules, dedupe, push notifications. Lives on a
dedicated event loop; never reuses LinuxDo/linuxdo fetchers or the AI
reply loop. See ``Plans.md`` for the full sprint contract.
"""
