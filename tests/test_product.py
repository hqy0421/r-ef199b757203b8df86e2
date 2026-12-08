"""Public tests on real pen input, stored review, and the HTTP entry point."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from http.server import ThreadingHTTPServer

from inkequate.expr import node, subtree_ink, walk
from inkequate.review import Conflict, Reviews
from inkequate.web import handler_for, samples


class Product(TestCase):
    def setUp(self):
        files = TemporaryDirectory()
        self.addCleanup(files.cleanup)
        self.db = Path(files.name) / "boards.sqlite3"
        self.reviews = Reviews(self.db)
        self.samples = samples()

    def save(self, name):
        batch = self.samples[name]
        return self.reviews.create(batch["strokes"], batch["title"])

    def test_nested_sample_has_roles_and_each_stroke_has_one_owner(self):
        board = self.save("nested")
        tree = board["tree"]
        self.assertEqual(tree["kind"], "frac")
        top, bottom = (tree["children"][role] for role in ("top", "bottom"))
        power = top["children"]["left"]
        self.assertEqual(power["children"]["sup"]["value"], "2")
        self.assertEqual(bottom["kind"], "root")
        indexed = bottom["children"]["body"]
        self.assertEqual(indexed["children"]["base"]["value"], "y")
        self.assertEqual(indexed["children"]["sub"]["value"], "1")
        self.assertCountEqual(subtree_ink(tree), [stroke["id"] for stroke in board["strokes"]])
        self.assertEqual(board["evidence"][bottom["id"]], subtree_ink(bottom))
        svg = ElementTree.fromstring(board["svg"])
        ids = [el.attrib["data-node"] for el in svg.iter() if "data-node" in el.attrib]
        self.assertCountEqual(ids, [part["id"] for part in walk(tree)])

    def test_two_roles_on_same_base(self):
        tree = self.save("scripts")["tree"]
        self.assertEqual({role: child["value"] for role, child in tree["children"].items()},
                         {"base": "x", "sub": "1", "sup": "2"})

    def test_partial_confirmation_persists_and_uses_revision(self):
        board = self.save("nested")
        identity, tree = board["id"], board["tree"]
        bottom = tree["children"]["bottom"]
        updated = self.reviews.revise(identity, 1, bottom["id"], "confirm")
        base = bottom["children"]["body"]["children"]["base"]
        with self.assertRaisesRegex(Conflict, "Release"):
            self.reviews.revise(identity, 2, base["id"], "label", "x")
        with self.assertRaisesRegex(Conflict, "Reopen"):
            self.reviews.revise(identity, 1, tree["id"], "swap")
        atom = tree["children"]["top"]["children"]["right"]
        self.reviews.revise(identity, updated["revision"], atom["id"], "label", "7")
        restored = Reviews(self.db).get(identity)
        self.assertEqual(restored["revision"], 3)
        self.assertEqual(restored["confirmed"], [bottom["id"]])
        self.assertEqual(restored["tree"]["children"]["bottom"], bottom)
        self.assertEqual(restored["tree"]["children"]["top"]["children"]["right"]["value"], "7")
        self.assertEqual(restored["strokes"], board["strokes"])
        self.assertCountEqual([p["id"] for p in walk(restored["tree"])],
                              [p["id"] for p in walk(tree)])

    def test_swapping_fraction_changes_roles_but_keeps_evidence(self):
        board = self.save("ratio")
        tree = board["tree"]
        edited = self.reviews.revise(board["id"], 1, tree["id"], "swap")
        self.assertEqual(edited["tree"]["children"]["top"], tree["children"]["bottom"])
        self.assertEqual(edited["tree"]["children"]["bottom"], tree["children"]["top"])
        self.assertEqual(set(edited["evidence"][tree["id"]]), set(board["evidence"][tree["id"]]))
        self.assertNotEqual(edited["svg"], board["svg"])

    def test_compare_supported_and_unknown(self):
        first, second, nested = [self.save(name) for name in ("xy", "yx", "nested")]
        self.assertEqual(self.reviews.compare(first["id"], second["id"])["result"], "equivalent")
        self.assertEqual(self.reviews.compare(first["id"], first["id"])["result"], "same-structure")
        right = second["tree"]["children"]["right"]
        self.reviews.revise(second["id"], 1, right["id"], "label", "7")
        difference = self.reviews.compare(first["id"], second["id"])
        self.assertEqual(difference["result"], "different")
        self.assertEqual(difference["revisions"], [1, 2])
        self.assertEqual(self.reviews.compare(first["id"], nested["id"])["result"], "unknown")

    def test_adapter_uses_contract(self):
        class Stub:
            name = "Unit test shape adapter"

            def suggest(self, strokes):
                return node("atom", value="3", ink=(item.id for item in strokes))

        review = Reviews(self.db, Stub()).create([[[10, 10], [10, 30]]], "One stroke")
        self.assertEqual((review["adapter"], review["tree"]["value"]), (Stub.name, "3"))

    def test_http_review_from_sample_and_reopen(self):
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
                return urlopen(req, timeout=5)

            try:
                with request("/") as response:
                    self.assertIn(b"Suggest structure", response.read())
                with request("/api/samples") as response:
                    sample = next(row for row in json.load(response)["samples"] if row["id"] == "ratio")
                with request("/api/boards", sample) as response:
                    self.assertEqual(response.status, 201)
                    board = json.load(response)
                path = "/api/boards/" + board["id"]
                edit = {"revision": 1, "node": board["tree"]["id"], "operation": "swap"}
                with request(path + "/review", edit) as response:
                    self.assertEqual(json.load(response)["revision"], 2)
                with self.assertRaises(HTTPError) as stale:
                    request(path + "/review", edit)
                self.assertEqual(stale.exception.code, 409)
                stale.exception.close()
                with request(path) as response:
                    self.assertEqual(json.load(response)["tree"]["children"]["top"]["value"], "2")
                with self.assertRaises(HTTPError) as rejected:
                    request("/api/boards", {"title": "Out of bounds", "strokes": [[[-1, 0]]]})
                self.assertEqual(rejected.exception.code, 422)
                rejected.exception.close()
                with request("/api/boards") as response:
                    self.assertEqual(len(json.load(response)), 1)
            finally:
                server.shutdown()
                worker.join()
