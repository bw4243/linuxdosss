# Web Monitor GUI API Usability PRD

## Goal

Review whether current GUI and API surfaces let an operator configure and observe keyword monitoring and CDKey monitoring without expanding Web Admin as a platform.

## Requirements

1. Record keyword monitor GUI entry points.
2. Record CDKey GUI/Web Admin entry points.
3. Record CDKey settings, risk acknowledgement, history, runs, and manual claim API behavior.
4. Run focused GUI/API tests.
5. Decide whether UI/API implementation is needed.

## Acceptance Criteria

1. Research notes identify current monitoring entry points and risk gates.
2. `pytest content_watch/tests/test_watch_tab.py web_admin/tests/test_watch_api.py -q` passes.
3. Decision states whether implementation is needed.
