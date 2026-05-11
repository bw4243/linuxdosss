# Batch Rule Operations + Built-in Templates

## Goal

Add bulk rule management and a built-in rule template library so operators can quickly bootstrap common monitoring scenarios.

## Requirements

1. **Batch operations**
   - `POST /watch/rules/bulk` — accepts array of rule objects, upserts all.
   - `DELETE /watch/rules/bulk` — accepts array of rule names, deletes all.
   - `PATCH /watch/rules/bulk` — accepts array of `{name, enabled}` to toggle multiple rules.
   - Validation errors return per-rule detail.

2. **Built-in templates**
   - `GET /watch/templates` — returns list of built-in rule templates.
   - `POST /watch/templates/{template_id}/apply` — creates a rule from template (operator can override fields).
   - Templates are hardcoded in a Python module (no DB), covering:
     - `lottery` — 抽奖帖监控
     - `deals` — 优惠/限免
     - `github_release` — GitHub release 通知
     - `zero_day` — 0day/漏洞
     - `hiring` — 招聘信息

## Acceptance Criteria

- [ ] Bulk upsert/delete/toggle work with proper validation.
- [ ] Templates list returns all built-in templates with metadata.
- [ ] Apply template creates a rule with sensible defaults.
- [ ] RBAC: operator+ for all write operations.
- [ ] Tests cover bulk operations and template apply.

## Out of Scope

- User-defined templates.
- Template versioning.
- Template import/export.
