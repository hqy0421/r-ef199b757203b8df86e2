import csv
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from inkequate.classroom.packets import Lessons
from inkequate.classroom.queue import review_queue
from inkequate.classroom.report import criteria_sheet, csv_report, html_report
from inkequate.classroom.variants import variants
from inkequate.review import Conflict, Reviews

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = {row["id"]: row for row in json.loads((ROOT / "samples/boards.json").read_bytes())}


class LessonTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "work.sqlite"
        self.reviews = Reviews(self.db)
        self.lessons = Lessons(self.reviews)
        self.lesson = self.lessons.create({"title": "Nested markup", "purpose": "Verify structure <strictly>",
            "criteria": [{"label": "Roles", "weight": 1}, {"label": "Borders", "weight": 4, "guide": "Check bars"}]})

    def board(self, key):
        sheet = EXAMPLES[key]
        return self.reviews.create(sheet["strokes"], sheet["title"])

    def edit(self, action, **settings):
        self.lesson = self.lessons.edit(self.lesson["id"], dict(action=action, revision=self.lesson["revision"], **settings))

    def attach(self, board, label):
        self.edit("attach", board=board["id"], board_revision=board["revision"], label=label)
        return self.lesson["cards"][-1]

    def mark(self, card, criterion, state, node=None, note=""):
        self.edit("mark", card=card["id"], criterion=criterion, mark={"state": state, "node": node, "note": note})

    def test_attach_uses_saved_native_board_revision_and_reopens(self):
        original = self.board("nested")
        card = self.attach(original, "Nested whiteboard")
        last = self.reviews.revise(original["id"], 1, original["tree"]["id"], "confirm")
        self.assertEqual(last["revision"], 2)
        with self.assertRaisesRegex(Conflict, "revision"):
            self.attach(original, "No longer available in the base archive")
        reopened = Lessons(Reviews(self.db))
        evidence = reopened.evidence(self.lesson["id"], card["id"])
        self.assertEqual(evidence["tree"], original["tree"])
        self.assertEqual(evidence["confirmed"], [])
        self.assertEqual(evidence["revision"], 1)

    def test_marks_need_matching_evidence_and_freeze_when_closed(self):
        original = self.board("nested")
        card = self.attach(original, "Nested")
        with self.assertRaisesRegex(ValueError, "another board"):
            self.mark(card, "c1", "review", node="unrelated", note="Wrong shape")
        with self.assertRaisesRegex(ValueError, "further review"):
            self.mark(card, "c1", "review")
        self.mark(card, "c1", "review", original["tree"]["id"], "Review shape")
        with self.assertRaisesRegex(Conflict, "every card"):
            self.edit("close")
        self.mark(card, "c2", "not_applicable")
        self.edit("close")
        with self.assertRaisesRegex(Conflict, "Reopen"):
            self.mark(card, "c1", "met")
        self.edit("reopen")
        self.mark(card, "c1", "met")
        self.assertEqual(self.lesson["summary"]["met_weight"], 1)
        self.assertEqual(self.lesson["summary"]["applicable_weight"], 1)

    def test_queue_order_handoff_and_csv_on_real_saved_structure(self):
        original = self.board("nested")
        card = self.attach(original, "Nested")
        self.mark(card, "c1", "review", original["tree"]["id"], "=Review the root")
        rev, source = self.lessons.bundle(self.lesson["id"])
        pending = review_queue(source, rev, "any", "", "priority")
        self.assertEqual([row["criterion"] for row in pending["items"]], ["c2", "c1"])
        self.assertEqual(review_queue(source, rev, "review", "c1", "packet")["items"][0]["part"], "Expression")
        raw = csv_report(source, rev).decode("utf-8-sig")
        rows = list(csv.DictReader(StringIO(raw)))
        self.assertEqual(rows[0]["note"], "'=Review the root")
        self.assertEqual(rows[0]["board_revision"], "1")
        self.assertIn("Borders,4,1,1", criteria_sheet(source, rev).decode("utf-8-sig"))
        printed = html_report(source, rev).decode()
        self.assertIn("Verify structure &lt;strictly&gt;", printed)
        self.assertIn("stroke=", printed)
        self.assertIn("Reviewed expression", printed)

    def test_variants_use_native_algebra_without_merging_raw_evidence(self):
        commutative = [name for name in EXAMPLES if name != "nested"]
        self.assertGreaterEqual(len(commutative), 2)
        cards = [self.attach(self.board(name), name) for name in commutative[:2]]
        rev, source = self.lessons.bundle(self.lesson["id"])
        report = variants(source, rev)
        self.assertEqual(report["distinct_structures"], 2)
        self.assertEqual(report["pairs"][0]["result"], "equivalent")
        self.assertEqual(report["pairs"][0]["left"]["id"], cards[0]["id"])

