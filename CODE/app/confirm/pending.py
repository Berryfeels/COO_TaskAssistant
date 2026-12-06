"""Pending lifecycle service (spec 5.3): confirmation matching only.

Reminders/expiry were removed together with the hourly scheduler; pending
rows are matched and applied, never reminded or auto-cancelled.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from ..config import Settings
from ..schema import Card
from ..storage.db import DB, PendingRow


@dataclass
class PendingDecision:
    """Outcome of matching a user reply against active pending actions."""
    kind: str                     # "confirm" | "ambiguous" | "not_confirmation"
    pending_id: Optional[str] = None
    card: Optional[Card] = None
    active: Optional[list[PendingRow]] = None


class PendingService:
    def __init__(self, db: DB, settings: Settings):
        self.db = db
        self.settings = settings

    # -- creation ------------------------------------------------------------
    def save(self, user_id: str, card: Card, created_at: float) -> str:
        return self.db.pending_save(user_id, card, created_at)

    def active(self, user_id: str) -> list[PendingRow]:
        return self.db.pending_active(user_id)

    # -- confirmation matching (spec 5.3) --------------------------------------
    def match_confirmation(self, user_id: str, text: str) -> PendingDecision:
        """A reply is a confirmation if it contains a pending_id of an active
        action, or is a bare affirmative while exactly one action is active.

        Read-only: it NEVER changes the pending status. Trello is the source
        of truth, so the DB may be marked "applied" only AFTER the Trello
        write has succeeded (the pipeline calls apply_by_id for that)."""
        active = self.db.pending_active(user_id)
        if not active:
            return PendingDecision("not_confirmation")

        ids = {p.pending_id for p in active}
        m = re.search(r"\bOK\b|\bYES\b|\bCONFIRM\b", text.upper())
        ref = re.search(r"\b(" + "|".join(ids) + r")\b", text.upper())

        if ref:
            if m:
                return self._lookup(ref.group(1))
            return PendingDecision("not_confirmation", active=active)

        if m and len(active) == 1:
            return self._lookup(active[0].pending_id)

        if m:
            return PendingDecision("ambiguous", active=active)

        return PendingDecision("not_confirmation", active=active)

    def _lookup(self, pending_id: str) -> PendingDecision:
        row = self.db.pending_get(pending_id)      # read only, no status change
        if row is None:
            return PendingDecision("not_confirmation")
        return PendingDecision("confirm", pending_id=pending_id, card=row.card)

    def apply_by_id(self, pending_id: str) -> Optional[Card]:
        return self.db.pending_set_status(pending_id, "applied")
