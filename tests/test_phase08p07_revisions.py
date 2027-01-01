"""Session boundaries, held history and policy changes."""
import json
import unittest
from dataclasses import asdict
from glimmerbench import phase08p01_campaigns as plans, phase08p07_revisions as revisions


class Revisions(unittest.TestCase):
    def test_history_and_expiry(self):
        cases = plans.schedule("H")
        self.assertEqual(len(cases),192)
        rows = []
        for c in cases:
            body = c.request(rows)
            self.assertEqual(body["keep_alive"],"5s" if c.turn==12 else "3m")
            self.assertEqual(len(body["messages"]),2*c.turn-1)
            if c.warm:
                self.assertEqual(body["messages"][-2]["content"],str(c.turn-1))
            rows.append(dict(case=asdict(c),submission=str(c.turn)))
        with self.assertRaises(ValueError):
            cases[2].request(rows[:1])
        with self.assertRaises(ValueError):
            cases[13].request(rows[:1])

    def test_override_rollback_and_stale_replies(self):
        def calc(turn):
            return revisions.expected("python",turn,5,1,1,0,2,9)
        self.assertEqual([calc(i) for i in (4,5,9,10,11,12)],[-5,9,9,9,-5,-5])
        self.assertEqual(revisions.expected("python",8,5,1,0,0,0,9),4)
        self.assertEqual(revisions.expected("python",9,5,1,0,0,0,9),4)
        self.assertEqual(revisions.expected("java",9,5,1,0,0,0,9),6)
        for c in plans.schedule("H")[:12]:
            item = revisions.item(c.task,c.turn)
            answer = json.dumps(dict(edit="x-y if x>=y else 0",predictions=item.expected))
            self.assertEqual(revisions.score(c,answer)["outcome"],"pass" if c.turn==1 else "wrong_edit")
