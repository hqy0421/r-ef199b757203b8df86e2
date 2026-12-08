"""Selection-local re-formation from the board's existing pen strokes."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from http.server import ThreadingHTTPServer

from inkequate.boards.review import Conflict, Reviews
from inkequate.expression.expr import signature, walk
from inkequate.expression.reform import rebuild_selection
from inkequate.web import handler_for

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = {row["id"]: row for row in json.loads((ROOT / "samples" / "boards.json").read_bytes())}

# A compact stacked arrangement whose fraction bar is only 18 units wide.
# The whole-board adapter honours its 23-unit bar cutoff and saves it as the
# one-line subtraction "x - 2"; the selection-local reform reads the stacked
# geometry and rebuilds it as a fraction.
PIECE = [
    [[90, 52], [110, 72]],
    [[110, 52], [90, 72]],
    [[91, 90], [109, 90]],
    [[96, 108], [106, 108], [108, 112], [105, 116], [95, 124], [108, 124]],
]

# The same misread piece followed by an already-correct "+ y" neighbour.
NEIGHBOR = [
    [[160, 90], [178, 90]],
    [[169, 81], [169, 99]],
    [[211, 87], [222, 98], [230.8, 87], [222, 100.2], [215.4, 109]],
]
SCENE = PIECE + NEIGHBOR


class ReformTest(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "boards.sqlite3"
        self.reviews = Reviews(self.db)

    def create(self, strokes, title="Reform fixture"):
        return self.reviews.create(strokes, title)

    def test_line_selection_reforms_to_fraction_keeping_outside_and_confirmations(self):
        board = self.create(SCENE, "A small wrong piece inside the board")
        tree = board["tree"]
        self.assertEqual((tree["kind"], tree["value"]), ("binary", "+"))
        line = tree["children"]["left"]
        self.assertEqual((line["kind"], line["value"]), ("binary", "-"))
        self.assertEqual(line["ink"], ["s3"])
        y_atom = tree["children"]["right"]
        self.assertEqual((y_atom["kind"], y_atom["value"], y_atom["ink"]), ("atom", "y", ["s7"]))

        root_id, line_id, y_id = tree["id"], line["id"], y_atom["id"]

        # The neighbouring y is already checked; protect it before the repair.
        confirmed = self.reviews.revise(board["id"], 1, y_id, "confirm")
        self.assertEqual(confirmed["revision"], 2)

        updated = self.reviews.revise(board["id"], 2, line_id, "reform")
        self.assertEqual(updated["revision"], 3)
        new_tree = updated["tree"]

        # Everything outside the selected sub-expression keeps its identity and shape.
        self.assertEqual(new_tree["id"], root_id)
        self.assertEqual((new_tree["kind"], new_tree["value"], new_tree["ink"]),
                         ("binary", "+", ["s5", "s6"]))
        self.assertEqual(new_tree["children"]["right"]["id"], y_id)
        self.assertEqual(new_tree["children"]["right"]["value"], "y")
        self.assertEqual(new_tree["children"]["right"]["ink"], ["s7"])

        # The selected identity is carried by the rebuilt fraction root.
        frac = new_tree["children"]["left"]
        self.assertEqual(frac["id"], line_id)
        self.assertEqual(frac["kind"], "frac")
        self.assertEqual(frac["ink"], ["s3"])
        top, bottom = frac["children"]["top"], frac["children"]["bottom"]
        self.assertEqual((top["kind"], top["value"], top["ink"]), ("atom", "x", ["s1", "s2"]))
        self.assertEqual((bottom["kind"], bottom["value"], bottom["ink"]), ("atom", "2", ["s4"]))

        # The outside confirmation survives; the board and raw strokes are the same.
        self.assertEqual(updated["confirmed"], [y_id])
        self.assertEqual(updated["id"], board["id"])
        self.assertEqual([stroke["id"] for stroke in updated["strokes"]],
                         [f"s{i}" for i in range(1, len(SCENE) + 1)])
        self.assertEqual(updated["strokes"], board["strokes"])
        self.assertEqual(updated["loose"], [])
        self.assertEqual(
            {stroke for part in walk(new_tree) for stroke in part["ink"]},
            {stroke["id"] for stroke in updated["strokes"]})

        # The typeset SVG addresses exactly the new node identities.
        svg_ids = {el.attrib["data-node"] for el in ElementTree.fromstring(updated["svg"]).iter()
                   if "data-node" in el.attrib}
        self.assertEqual(svg_ids, {part["id"] for part in walk(new_tree)})
        self.assertIn(line_id, svg_ids)

        # Reopening the stored board keeps the revision, structure and confirmation.
        reopened = Reviews(self.db).get(board["id"])
        self.assertEqual(reopened["revision"], 3)
        self.assertEqual(reopened["confirmed"], [y_id])
        self.assertEqual(reopened["loose"], [])
        reopened_frac = reopened["tree"]["children"]["left"]
        self.assertEqual((reopened_frac["id"], reopened_frac["kind"]), (line_id, "frac"))
        self.assertEqual(reopened_frac["children"]["bottom"]["value"], "2")

    def test_reform_is_rejected_when_the_selection_contains_a_confirmation(self):
        board = self.create(PIECE, "Line with a checked descendant")
        root = board["tree"]
        two_atom = root["children"]["right"]
        confirmed = self.reviews.revise(board["id"], 1, two_atom["id"], "confirm")
        self.assertEqual(confirmed["revision"], 2)

        with self.assertRaisesRegex(Conflict, "confirmed part"):
            self.reviews.revise(board["id"], 2, root["id"], "reform")

        # The rejected replacement leaves revision, confirmation and tree untouched.
        fresh = self.reviews.get(board["id"])
        self.assertEqual(fresh["revision"], 2)
        self.assertEqual(fresh["confirmed"], [two_atom["id"]])
        self.assertEqual(fresh["tree"]["id"], root["id"])
        self.assertEqual(fresh["tree"]["kind"], "binary")
        self.assertEqual(fresh["tree"]["children"]["right"]["id"], two_atom["id"])

        # A confirmation on the selected node itself uses the existing protection rule.
        other = self.create(PIECE, "Line with checked root")
        checked = self.reviews.revise(other["id"], 1, other["tree"]["id"], "confirm")
        with self.assertRaisesRegex(Conflict, "Release the confirmation"):
            self.reviews.revise(other["id"], checked["revision"], other["tree"]["id"], "reform")
        self.assertEqual(self.reviews.get(other["id"])["revision"], 2)

    def test_unused_strokes_stay_annotated_and_never_double_owned(self):
        board = self.create(SCENE, "Whole selection reform leaves neighbours aside")
        updated = self.reviews.reform(board["id"], 1, board["tree"]["id"])
        self.assertEqual(updated["revision"], 2)

        # The fraction uses the four left-piece strokes; the + y neighbour strokes
        # were not consumed and are recorded as annotated loose ink.
        self.assertEqual(updated["loose"], ["s5", "s6", "s7"])
        self.assertEqual(updated["unused"], ["s5", "s6", "s7"])
        self.assertEqual(updated["leftover"], ["s5", "s6", "s7"])

        all_ids = {stroke["id"] for stroke in updated["strokes"]}
        owned = [stroke for part in walk(updated["tree"]) for stroke in part["ink"]]
        self.assertEqual(set(owned), {"s1", "s2", "s3", "s4"})
        self.assertEqual(len(owned), len(set(owned)))
        self.assertTrue(set(updated["loose"]).isdisjoint(owned))
        self.assertEqual(set(owned) | set(updated["loose"]), all_ids)

        # The rebuilt root keeps the board root identity and is now a fraction.
        self.assertEqual(updated["tree"]["id"], board["tree"]["id"])
        self.assertEqual(updated["tree"]["kind"], "frac")

        reopened = Reviews(self.db).get(board["id"])
        self.assertEqual(reopened["revision"], 2)
        self.assertEqual(reopened["loose"], ["s5", "s6", "s7"])
        self.assertEqual(reopened["tree"]["kind"], "frac")

    def test_rebuild_engine_keeps_unreadable_and_excluded_strokes_loose(self):
        records = [{"id": f"s{i}", "points": points} for i, points in enumerate(
            PIECE
            + [[[600, 20], [602, 22]]]                                   # distant tap -> '*'
            + [[[300, 200], [312, 214], [300, 226], [314, 238],
                [302, 250], [316, 262]]],                               # unreadable scribble
            start=1)]
        result = rebuild_selection(records)
        self.assertEqual(result.structure, "frac")
        self.assertEqual(result.loose, ("s5", "s6"))
        owned = {stroke for part in walk(result.tree) for stroke in part["ink"]}
        self.assertEqual(owned, {"s1", "s2", "s3", "s4"})
        self.assertEqual(set(result.loose) | owned, {f"s{i}" for i in range(1, 7)})

        with self.assertRaises(ValueError):
            rebuild_selection([{"id": "s1", "points": [[0, 0], [1, 1]]}])
        with self.assertRaises(ValueError):
            rebuild_selection([])

    def test_reform_is_faithful_on_the_nested_sample(self):
        nested = self.create(EXAMPLES["nested"]["strokes"], EXAMPLES["nested"]["title"])
        original_signature = signature(nested["tree"])
        updated = self.reviews.reform(nested["id"], 1, nested["tree"]["id"])
        self.assertEqual(updated["revision"], 2)
        self.assertEqual(updated["loose"], [])
        self.assertEqual(signature(updated["tree"]), original_signature)
        self.assertEqual(updated["tree"]["kind"], "frac")
        top = updated["tree"]["children"]["top"]
        self.assertEqual(top["children"]["left"]["children"]["sup"]["value"], "2")
        self.assertEqual(updated["tree"]["children"]["bottom"]["kind"], "root")

    def test_http_reform_endpoint_review_alias_and_confirmation_conflict(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), handler_for(self.reviews)) as server:
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            base = f"http://127.0.0.1:{server.server_port}"

            def request(path, payload=None):
                if payload is None:
                    req = Request(base + path)
                else:
                    req = Request(base + path, json.dumps(payload).encode(),
                                  {"Content-Type": "application/json"})
                try:
                    with urlopen(req, timeout=5) as response:
                        return response.status, json.load(response)
                except HTTPError as error:
                    return error.code, json.loads(error.read())

            try:
                status, board = request("/api/boards", {"strokes": SCENE, "title": "HTTP reform"})
                self.assertEqual(status, 201)
                path = "/api/boards/" + board["id"]
                line_id = board["tree"]["children"]["left"]["id"]

                status, reformed = request(path + "/reform", {"revision": 1, "node": line_id})
                self.assertEqual(status, 200)
                self.assertEqual(reformed["revision"], 2)
                self.assertEqual(reformed["tree"]["children"]["left"]["kind"], "frac")
                self.assertEqual(reformed["tree"]["children"]["left"]["id"], line_id)

                status, piece = request("/api/boards", {"strokes": PIECE, "title": "HTTP guard"})
                self.assertEqual(status, 201)
                piece_path = "/api/boards/" + piece["id"]
                root_id = piece["tree"]["id"]
                two_id = piece["tree"]["children"]["right"]["id"]
                status, _ = request(piece_path + "/review",
                                    {"revision": 1, "node": two_id, "operation": "confirm"})
                self.assertEqual(status, 200)
                status, rejected = request(piece_path + "/review",
                                           {"revision": 2, "node": root_id,
                                            "operation": "restructure"})
                self.assertEqual(status, 409)
                self.assertIn("confirmation", rejected["error"])

                # The dedicated endpoint also honours the optimistic revision.
                status, stale = request(path + "/reform", {"revision": 1, "node": line_id})
                self.assertEqual(status, 409)
                self.assertIn("changed", stale["error"])
            finally:
                server.shutdown()
                worker.join()
