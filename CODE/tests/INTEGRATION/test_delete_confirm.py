"""Integration: Action.delete is destructive, so it is never applied
immediately. The pipeline saves a pending and asks for an explicit
confirmation; only the "OK <pending_id>" reply (handled in step 1) performs
the Trello DELETE. Every other write action stays immediate."""
import re
import unittest

from app.schema import Action, Card
from CODE.tests.SHARED.base import incoming, last_reply, make_pipeline


def delete_card(card_id="c1", title="Call supplier"):
    return Card(action=Action.delete, target_card_id=card_id, title=title)


def with_card(h, card_id="c1", name="Call supplier"):
    h.trello.cards.append({"id": card_id, "name": name, "closed": False})
    return h


def pending_id_of(reply):
    m = re.search(r"\[(P[A-Z0-9]{6})\]", reply)
    assert m, f"no pending id in reply: {reply!r}"
    return m.group(1)


class TestDeleteRequiresConfirmation(unittest.TestCase):
    def test_delete_is_not_applied_immediately(self):
        h = with_card(make_pipeline(script=[delete_card()]))
        incoming(h.pipe, "u", "m1", "delete card Call supplier")
        # nothing written to Trello, card still on the board
        self.assertFalse(any(c[0] == "delete_card" for c in h.trello.calls))
        self.assertEqual([c["id"] for c in h.trello.cards], ["c1"])
        # a pending was saved and the user was asked to confirm
        active = h.pending.active("u")
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0].card.action, Action.delete)
        reply = last_reply(h.gateway, "u")
        self.assertIn("Delete card 'Call supplier'", reply)
        self.assertIn("cannot be undone", reply)
        self.assertIn("OK " + active[0].pending_id, reply)

    def test_ok_pending_id_deletes_the_card(self):
        h = with_card(make_pipeline(script=[delete_card()]))
        incoming(h.pipe, "u", "m1", "delete card Call supplier")
        pid = pending_id_of(last_reply(h.gateway, "u"))
        incoming(h.pipe, "u", "m2", f"OK {pid}")
        self.assertIn(("delete_card", "c1"), h.trello.calls)
        self.assertEqual(h.trello.cards, [])          # really gone
        self.assertEqual(h.pending.active("u"), [])   # pending applied
        self.assertIn("deleted in Trello", last_reply(h.gateway, "u"))

    def test_bare_ok_with_single_pending_deletes(self):
        h = with_card(make_pipeline(script=[delete_card()]))
        incoming(h.pipe, "u", "m1", "delete card Call supplier")
        incoming(h.pipe, "u", "m2", "OK")
        self.assertEqual(h.trello.cards, [])

    def test_unrelated_reply_does_not_delete(self):
        h = with_card(make_pipeline(script=[delete_card(), Card(
            action=Action.chat, reply="no problem")]))
        incoming(h.pipe, "u", "m1", "delete card Call supplier")
        incoming(h.pipe, "u", "m2", "wait, not yet")
        self.assertEqual([c["id"] for c in h.trello.cards], ["c1"])
        self.assertEqual(len(h.pending.active("u")), 1)   # still pending
        self.assertEqual(last_reply(h.gateway, "u"), "no problem")

    def test_failed_delete_keeps_pending_for_retry(self):
        h = with_card(make_pipeline(script=[delete_card()]))
        incoming(h.pipe, "u", "m1", "delete card Call supplier")
        pid = pending_id_of(last_reply(h.gateway, "u"))
        h.trello.fail_next(RuntimeError("HTTP 500"))
        incoming(h.pipe, "u", "m2", f"OK {pid}")
        self.assertEqual([c["id"] for c in h.trello.cards], ["c1"])
        self.assertEqual(len(h.pending.active("u")), 1)   # retryable
        self.assertIn("could not write", last_reply(h.gateway, "u"))
        # retry succeeds
        incoming(h.pipe, "u", "m3", f"OK {pid}")
        self.assertEqual(h.trello.cards, [])

    def test_other_writes_stay_immediate(self):
        h = with_card(make_pipeline(script=[Card(
            action=Action.archive, target_card_id="c1", closed=True)]))
        incoming(h.pipe, "u", "m1", "archive card Call supplier")
        self.assertTrue(h.trello.cards[0]["closed"])
        self.assertEqual(h.pending.active("u"), [])
