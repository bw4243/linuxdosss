"""UseCaseResult — shared value object for AI reply use cases.

Introduced in B2a. Used to express the four terminal states of a single
reply use case: ``skipped`` (gate blocked), ``drafted`` (generation ok,
not yet published), ``published`` (posted to the forum), ``failed``
(generation or publish error).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional

Outcome = Literal["skipped", "drafted", "published", "failed"]


@dataclass(frozen=True)
class UseCaseResult:
    outcome: Outcome
    reason: str = ""
    draft: Optional[str] = None
    error: Optional[str] = None
