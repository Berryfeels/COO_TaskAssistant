"""Unit tests for the on-demand kDrive scan command (Action.kdrive_scan):
the LLM recognizes the request in any form, the pipeline enforces the user
allowlist (KDRIVE_TRIGGER_USERS) via the Trello member full name, and only
then runs the scan hook."""
import asyncio
import unittest

from app.schema import Action, Card
from tests.SHARED.base import make_pipeline


def _scan_card() -> Card:
    return Card(action=Action.kdrive_scan, title="")


def _run(pipe, user_id, text, msg_id="m1"):
    asyncio.run(pipe.handle_incoming(user_id, msg_id, text))


class TestKDriveScanCommand(unittest.TestCase):
    def test_allowed_user_triggers_hook(self):
        h = make_pipeline(script=[_scan_card()])
        h.db.upsert_user("u1", "m1")          # m1 = Stefano Di Puma
        calls = []

        async def hook():
            calls.append(1)
            return 2

        h.pipe.kdrive_scan_hook = hook
        _run(h.pipe, "u1", "process the new kdrive recordings")
        self.assertEqual(calls, [1])
        self.assertTrue(any("2 new recording" in t for _, t in h.gateway.sent))
        self.assertTrue(h.db.already_processed("m1"))

    def test_first_name_also_matches(self):
        h = make_pipeline(script=[_scan_card(), _scan_card()])
        h.db.upsert_user("u1", "m1")          # fullName "Stefano Di Puma"
        h.pipe.settings = h.settings.__class__(**{**h.settings.__dict__,
                                                   "kdrive_trigger_users": "Robert"})
        # Stefano is NOT in the allowlist now -> denied; use a Robert member
        h.trello.members.append({"id": "m9", "fullName": "Robert"})
        h.db.upsert_user("u2", "m9")
        called = []
        h.pipe.kdrive_scan_hook = lambda: called.append(1) or asyncio.sleep(0, 0)
        _run(h.pipe, "u1", "trascrivi i nuovi audio", msg_id="a")
        self.assertEqual(called, [])          # Stefano not allowed here
        self.assertTrue(any("only authorized" in t for _, t in h.gateway.sent))
        _run(h.pipe, "u2", "trascrivi i nuovi audio", msg_id="b")
        self.assertEqual(len(called), 1)       # Robert allowed by first name

    def test_unknown_user_is_denied(self):
        h = make_pipeline(script=[_scan_card()])
        called = []

        async def hook():
            called.append(1)
            return 0

        h.pipe.kdrive_scan_hook = hook
        _run(h.pipe, "ghost", "check kdrive please")
        self.assertEqual(called, [])
        self.assertTrue(any("only authorized" in t for _, t in h.gateway.sent))

    def test_no_hook_configured_reports_it(self):
        h = make_pipeline(script=[_scan_card()])
        h.db.upsert_user("u1", "m1")
        _run(h.pipe, "u1", "scan kdrive")
        self.assertTrue(any("not configured" in t for _, t in h.gateway.sent))


if __name__ == "__main__":
    unittest.main()
