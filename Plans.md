# Plans.md - Harness v2 Format

**DoD Column**: Definition of Done (measurable acceptance criteria).
**Depends**: Task IDs this blocks or is blocked by.
**Status**: cc:TODO | cc:WIP | cc:完了 [hash]

## Current Sprint / Active Tasks (Self-Validated by Cursor PM + Coding Agent)

**Task 2 (restore-lost-logic)**: Restore lost business logic (likes, brushing, auto-post)
- **内容**: Use git show/log/diff from anchor commit 951057f (v8.2 "完善所有功能") to extract and reinstate complete like(点赞)/刷帖/auto-post handlers in linux_do_gui.py (and sync to headless). Keep v8.4+ safety (default rates low/OFF, risk warnings, stealth/random delays).
- **DoD**: 
  - Missing click/loop/JS handlers restored via targeted patches (logs show actions when enabled).
  - GUI toggles/stats/progress work; no regression in browse modes (verified by expanded test_floor_climbing.py).
  - Reviewer APPROVE, pytest green, feature_list.json updated (passes: true).
  - Documented in project-analysis.md.
- **Depends**: None
- **Status**: cc:完了 [631f528]
- **Owner**: Coding Agent
- **Effort**: high (ultrathink - GUI complexity + history extraction)

**Task 3 (merge-auto-comment)**: Merge complete auto-comment/review logic from previous project
- **内容**: Integrate full auto-comment (68 templates + LinuxDo.ai_reply AI mode) into GUI reply handler and LinuxDo/ without duplication. Add smart toggle, risk reminders, update docs.
- **DoD**: 
  - Independent toggle works with existing pipeline; statistics updated; no conflicts with stealth/like.
  - LinuxDo/AI_REPLY imported cleanly; reviewer APPROVE; tests pass; feature_list passes: true.
- **Depends**: Task 2 (shared GUI reply path)
- **Status**: cc:完了 [2bb2e08]
- **Owner**: Coding Agent
- **Effort**: high

**Decisions from Self-Validation (Cursor PM)**:
- Git anchor: 951057f (primary for full logic before v8.4 safety tweaks).
- AI_REPLY integration: Import from LinuxDo package as optional smart mode (fallback to templates).
- Test strategy: Expand test_floor_climbing.py with like/reply assertions; run in venv.

All undecided resolved. Both tasks highest priority, ready for implementation. (pm:awaiting-validation → cc:TODO complete.)

## Backlog
(unchanged)

## Completed
- 2026-04-17 Review sprint (commits 0b6565c / 602f838 / 385c890 / 478b26e / 4d3f03f):
  - P0-A: AIReplyManager.generate_reply_for_content() public facade + Bot persistent asyncio loop with 30s wait_for (0b6565c)
  - P0-B: Preview mode accounting moved into manager — AI_REPLY_PREVIEW_ONLY no longer bypasses rate-limit (0b6565c)
  - P1-A: Bot.close() ordering + JS payload type guard + single JS round-trip for main_author_id + do_reply required-content (0b6565c, 602f838)
  - P1-B: Root requirements.txt narrowed to GUI-only; LinuxDo/requirements.txt owns AI deps (385c890)
  - P1-C: Removed .codex stray file; .gitignore blocks AI-summary noise (478b26e)
  - P2: Gemini data-upload disclosure added to AI risk dialog; CHANGELOG aligned with AGENTS.md v8.4.2-private (4d3f03f)
- Known-debt flags for 2026-04-15/16 commits (bbab8aa / 631f528 / 2bb2e08 / 0b45731):
  mixed reformat + behavior changes in one commit; future work must separate
  `style:` reformats from `feat:`/`fix:` behavior deltas. Do not reproduce.
- Pending follow-up (non-urgent): `git mv` the already-tracked
  LinuxDo/TASK_*_SUMMARY.md and *_COMPLETE.md into LinuxDo/docs/archive/.
  Pattern is .gitignore-blocked but tracked copies remain.
- P1 regression fix: remove deprecated Supabase support from storage adapter (0786953)
- P1 regression fix: relax overly strict cf_clearance login check while preserving 401/403 recovery (4f5a447)
- Harness initialization + Analyzer Agent (bbab8aa)
- Self-validation round-trip (Cursor PM + Coding Agent)

Last updated: 2026-04-17


## Backlog
- Review/update workflows for LinuxDo/ structure (after core tasks)
- Docker improvements for auto-posting
- Add more project-specific rules to CLAUDE.md
- Full test coverage for restored features

## Completed
- Task #1: Secondary-dev harness initialization + project analysis (bbab8aa)
  - All doctor checks passed, files generated (CLAUDE.md, harness.toml, analysis docs, feature_list.json with core requirements as highest priority).
- Installed claude-code-harness, synced configs, verified with doctor.

## Retrospective Notes
- Focus on restoring lost logic (git-driven) and merging auto-comment without breaking safety defaults or existing features (per README warnings on auto-reply detection).
- High effort (ultrathink) for GUI changes (large file, history analysis, multiple modules).
- Use breezing/parallel for Tasks 2-3. Sprint contracts for DoD validation.
- Project is Linux.do forum automation fork emphasizing safe brushing (browse/like primary, comment secondary with warnings).

Last updated: 2026-04-15 by Secondary-Dev Analyzer Agent (harness-work initiated)
