# Web Monitor GUI And API Usability

## Keyword Monitor GUI Entry

- GUI main window exposes the native `内容监控` tab through `linux_do_gui_watch_tab.py` and `watch_tab_widgets.py`.
- The tab includes start, stop, restart, schedule save, rule editing, status polling, pending hits, and rule summaries.
- Schedule controls persist watch scan and batch-push intervals through the watch lifecycle schedule provider.

## CDKey Monitor Entry

- `watch_tab_widgets.py` defines `CDKEY_WEB_ADMIN_PATH = "/cdkey"`.
- The content monitoring toolbar shows a `CDKey 监控` button when `WatchLifecycle.open_cdkey_web_admin` is injected.
- `linux_do_gui.py` builds the CDKey URL from `publisher.web_ui_domain`, falling back to `http://localhost:8080`, then opens `/cdkey`.
- This means CDKey remains a Web Admin compatibility surface instead of a native Tk sub-panel.

## Web API Surface

- `GET /watch/cdkey/settings` reads CDKey settings.
- `PUT /watch/cdkey/settings` saves CDKey settings.
- `GET /watch/cdkey/history` lists detections.
- `GET /watch/cdkey/runs` lists recent CDKey runs.
- `POST /watch/cdkey/{detection_id}/claim` enqueues manual claim work instead of claiming synchronously.

## Risk Gates

- `PUT /watch/cdkey/settings` rejects invalid mode values.
- `auto_claim` requires `risk_acknowledged=true` unless risk acknowledgement is already stored.
- Manual claim requires an available claim executor.
- Manual claim also requires `risk_acknowledged=true`.
- Manual claim enqueues through `store.enqueue_cdkey_manual_claim(detection_id)`; the background claim tick performs the actual claim.

## Frontend Surface

`web_admin/frontend/src/pages/CDKeyPage.tsx` loads settings, history, and runs, and exposes:

- enabled toggle
- sources
- scan interval
- mode: push-only or auto-claim
- daily claim limit
- claim delay min/max
- dedup cooldown
- failure cooldown
- risk acknowledgement
- manual claim button for retryable statuses

## Test Result

```text
pytest content_watch/tests/test_watch_tab.py web_admin/tests/test_watch_api.py -q
122 passed in 58.69s
```

## Decision

Keep current GUI/Web Admin compatibility surfaces. Do not expand UI unless a concrete operator workflow is blocked.

No implementation is needed for this task.
