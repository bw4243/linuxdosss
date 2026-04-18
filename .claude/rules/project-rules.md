# Project-Specific Rules — linuxdosss

These rules apply to every agent working in this repo. They override
harness defaults wherever they conflict. Source of truth: the
"Conventions" section at the top of `Plans.md`; this file is a mirror so
plugin-provided agents (worker / reviewer / scaffolder) pick it up
without having to parse the full plan.

If you change a rule, update `Plans.md::Conventions` in the same commit
and keep the two in sync.

---

## 1. Task format

Every active task carries:

- **DoD**: measurable acceptance criteria; no task ships without one
- **Depends**: task IDs that block or are blocked by this one
- **Status**: `cc:TODO` | `cc:WIP` | `cc:完了 [commit-hash]`
- **Owner**: who executes (usually Coding Agent)
- **Effort**: `low` / `medium` / `high` — gut feel, not hours

A task without a DoD is not ready to pick up.

## 2. Coding rules

- **Atomic commits**: one task = one commit. No bundling unrelated changes.
- **Targeted Edit only**: never full-file rewrites unless the file is being created.
- **Syntax / type check before commit**: minimum `python3 -m py_compile <file>`
  on every changed Python file. If `mypy` / `ruff` is configured for that
  file, run it.
- **Never mix `style:` reformat with behavior deltas** (`feat:` / `fix:` /
  `refactor:`) in the same commit. Historical commits
  `bbab8aa / 631f528 / 2bb2e08 / 0b45731` violated this — do not reproduce.
  If a refactor lands on reformatted code, split into two commits.
- **Delete dead code** when you remove a feature. No `// kept for
  backcompat` tombstones unless there's a concrete caller you can't touch.
- **Don't touch unrelated files**. If the task is "A1 config unification",
  don't drive-by fix a typo in module Z.

## 3. Commit message rules

- Conventional prefix, in this order of precedence:
  `feat:` / `fix:` / `chore:` / `docs:` / `test:` / `style:` / `refactor:` / `perf:`
- **Subject** ≤72 chars, imperative mood (`add X`, not `added X`)
- **Body** explains **why**, not **what**; the diff already says what. If
  the change is non-obvious, include one short paragraph on rationale.
- Always include footer:
  ```
  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
  ```
  Update the model name if a different Claude model actually authored.
- Use HEREDOC so formatting survives the shell:
  ```bash
  git commit -m "$(cat <<'EOF'
  feat(scope): subject

  Body paragraph.

  Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
  EOF
  )"
  ```

## 4. Sync rules

- Mark the task `cc:完了 [hash]` in the **same commit** that completes it,
  or the immediate follow-up commit. Never let status lag by multiple
  commits — past stale `cc:TODO` entries caused confusion.
- `feature_list.json` is updated **per Phase completion**, not per task.
  The per-task tracker is `Plans.md`.
- `CHANGELOG.md` gets an entry on every merge to `main`, grouped under
  `[Unreleased]` until the next release.

## 5. Safety rules (HARD — never skip)

- **Never use** `--no-verify`, `--no-gpg-sign`, or any flag that bypasses
  pre-commit hooks. If a hook fails, fix the underlying issue.
- **Never force-push to `main`**. `git push --force-with-lease` to a
  feature branch is OK after asking.
- **Destructive ops require confirmation**: `rm -rf`, `git clean -f`,
  `git reset --hard`, `DROP TABLE`, `ALTER TABLE ... DROP COLUMN`,
  uninstalling dependencies.
- **AI content publishing gate**: any code path that posts to the live
  forum requires `settings.ai_reply.mode == "live"`. Default stays
  `dry_run`. Do not introduce new publish paths that bypass this check.
- **Never commit secrets**: `.env`, `*.pem`, `*credentials*`, `cookies.json`.
  If you spot one already tracked, stop and ask.

## 6. Review rules (reviewer agent)

- Flag any commit that mixes format + behavior
- Flag any added `private` attribute access across module boundaries
  (pattern: `obj._foo` from outside the defining module)
- Flag any new `asyncio.run()` call — prefer the Bot-owned persistent loop
- Flag `except Exception: pass` unless the caller explicitly documents why
- Flag hardcoded 2-replies / 5-replies / 30-minutes in code — those
  belong in `settings.ai_reply.*`
- Approve with `LGTM` only when DoD is verifiably met; otherwise request
  changes with a concrete diff suggestion

## 7. Anti-goals (do not do these even if asked abstractly)

- Do not create a new `src/` tree or do a four-layer split
  (domain/application/infrastructure/interfaces) — evolve inside
  `LinuxDo/linuxdo/` instead. See `Plans.md::Anti-goals`.
- Do not rename `TopicContent` / `Reply` to `ForumTopic` / `TopicSnapshot`.
- Do not introduce `topic_events` / event-sourcing tables.
- Do not preemptively abstract for "multi-site" or "multi-LLM". YAGNI.
- Do not downgrade the Tk GUI to a config-only panel unless `PD-1` in
  `Plans.md` has been resolved with "方向 B".

---

Last synchronized with `Plans.md::Conventions` on 2026-04-18.
