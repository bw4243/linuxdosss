"""content_watch.collectors — pluggable source-fetch backends.

Two backends ship under this package:

- ``api_collector`` (P0-6): primary path, wraps
  ``ai_comment_core.api_scraper.LinuxDoAPIClient``.
- ``gui_collector`` (P0-7, planned): fallback path, drives the GUI
  selenium session via the helpers extracted in P0-5.

The :class:`Collector` protocol (P1-1) lives next to the dispatcher
and is intentionally minimal. P0 collectors only need to implement
``fetch_topics``; the protocol is finalized when the dispatcher lands.
"""
