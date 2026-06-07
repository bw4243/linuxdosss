# Architecture Boundaries for Web Admin Watch Platform

## Observations

* `content_watch/` already contains the reusable watch core:
  * `service.py` — lifecycle / scheduler / runner ownership
  * `store.py` — watch data persistence facade
  * `watch_profile.py` — schedule/profile persistence
  * `scanner.py` / `pipeline.py` / `push.py` — scan → enrich → dedup → dispatch
  * `collectors/` — API-first collector plus optional GUI fallback
* `watch_tab_controller.py` is already headless and suitable for reuse in a Web Admin flow.
* GUI-specific code is concentrated in `linux_do_gui.py`, `linux_do_gui_watch_tab.py`, and `watch_tab_widgets.py`.
* The current watch runtime is assembled inside `linux_do_gui.py`, so the main refactor is to extract that assembly into a shared runtime factory/service module.

## Implications

* The Web Admin should reuse the same watch core and validation logic, but not the Tk widgets or tray code.
* The server-side database should be isolated from the desktop GUI database.
* A single server-owned `WatchService` instance should back the Web Admin to avoid duplicate scans/pushes.
* Browser fallback should be treated as optional on the server, not a hard dependency.

## Recommended Delivery Shape

1. Extract shared watch runtime assembly.
2. Add a web service shell with auth/RBAC.
3. Expose watch CRUD and lifecycle endpoints.
4. Add history/log/export views.
5. Harden tests and docs.
