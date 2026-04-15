# Plans.md

This file tracks all work using the Claude Code Harness. Use `harness-plan` skill or Task tools to manage tasks.

## Current Sprint / Active Tasks

- [ ] Task #1: Complete secondary-dev harness integration and verify all hooks
  - Status: In Progress
  - Owner: Claude
  - Blocked By: None
  - Details: Ensure CLAUDE.md is updated, memory configured, test with harness-work or similar.

## Backlog

- Add more project-specific rules to CLAUDE.md
- Review and update workflows for new LinuxDo/ structure
- Integrate AI reply features if not complete
- Docker improvements for auto-posting

## Completed

- Installed claude-code-harness plugin
- Ran harness-setup --type secondary-dev
- Created harness.toml with project config
- Synced hooks and .claude-plugin configs
- Verified with `harness doctor` (all checks passed)

## Retrospective Notes

- Project restructured with main logic in LinuxDo/ Python package
- Existing comprehensive CLAUDE.md in LinuxDo/CLAUDE.md provides detailed architecture, commands, and dev notes
- Focus on maintaining compatibility with existing Docker, GUI, headless modes
- Leverage harness for structured task management, automated reviews, memory persistence across sessions

**Usage:**
- Use `/harness-plan` or Skill(claude-code-harness:harness-plan) to manage this file
- Tasks are tracked via TaskCreate/TaskUpdate tools
- Memory is managed via the memory system at ~/.claude/projects/.../memory/
- For implementation, use harness-work agent team (breezing mode for parallel)

Last updated: 2026-04-15
