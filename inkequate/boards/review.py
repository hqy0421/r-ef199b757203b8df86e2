"""Revisioned teacher review of offline suggestions."""

from contextlib import closing
import json
import sqlite3
from uuid import uuid4

from ..expression.expr import LABELS, OPERATORS, compare, subtree_ink, validate, walk
from ..recognition.ink import read_strokes
from ..expression.layout import render
from ..recognition.suggest import OfflineSuggester


class Conflict(ValueError):
    pass


class BoardNotFound(LookupError):
    pass


class Reviews:
    def __init__(self, database, adapter=None):
        self.database = database
        self.adapter = adapter if adapter is not None else OfflineSuggester()
        with closing(self.connect()) as connection, connection:
            connection.execute("""CREATE TABLE IF NOT EXISTS boards (
                id TEXT PRIMARY KEY, revision INTEGER NOT NULL, payload TEXT NOT NULL
            )""")

    def connect(self):
        return sqlite3.connect(self.database)

    def create(self, rows, title):
        if not isinstance(title, str) or not title.strip() or len(title) > 80:
            raise ValueError("A title needs 1 to 80 characters.")
        strokes = read_strokes(rows)
        tree = self.adapter.suggest(strokes)
        validate(tree, {stroke.id for stroke in strokes})
        payload = {"title": title.strip(), "adapter": self.adapter.name,
                   "strokes": [stroke.record() for stroke in strokes],
                   "tree": tree, "confirmed": []}
        identity = uuid4().hex
        with closing(self.connect()) as connection, connection:
            connection.execute("INSERT INTO boards VALUES (?, 1, ?)", (identity, json.dumps(payload)))
        return self.get(identity)

    def load(self, connection, identity):
        row = connection.execute("SELECT revision, payload FROM boards WHERE id = ?", (identity,)).fetchone()
        if row is None:
            raise BoardNotFound("Board not found.")
        return row[0], json.loads(row[1])

    def get(self, identity):
        with closing(self.connect()) as connection:
            revision, payload = self.load(connection, identity)
        return self.present(identity, revision, payload)

    def list(self):
        with closing(self.connect()) as connection:
            return [{"id": identity, "revision": revision, "title": json.loads(payload)["title"]}
                    for identity, revision, payload in connection.execute(
                        "SELECT id, revision, payload FROM boards ORDER BY rowid DESC")]

    def present(self, identity, revision, payload):
        return dict(payload, id=identity, revision=revision, svg=render(payload["tree"]),
                    evidence={part["id"]: subtree_ink(part) for part in walk(payload["tree"])})

    def revise(self, identity, revision, target, operation, value=None):
        if type(revision) is not int:
            raise ValueError("Provide the revision visible in the review.")
        with closing(self.connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            current, payload = self.load(connection, identity)
            if revision != current:
                raise Conflict("This board was changed. Reopen it before saving another correction.")
            tree = payload["tree"]
            part = next((item for item in walk(tree) if item["id"] == target), None)
            if part is None:
                raise ValueError("Choose a node in the board.")
            confirmed = set(payload["confirmed"])
            if operation == "confirm":
                confirmed.add(target)
            elif operation == "unconfirm":
                confirmed.discard(target)
            else:
                for ancestor in walk(tree):
                    if ancestor["id"] in confirmed and any(item is part for item in walk(ancestor)):
                        raise Conflict("Release the confirmation containing this node before editing it.")
                self.correct(part, operation, value)
            validate(tree, {stroke["id"] for stroke in payload["strokes"]})
            payload["confirmed"] = sorted(confirmed)
            connection.execute("UPDATE boards SET revision = ?, payload = ? WHERE id = ?",
                               (current + 1, json.dumps(payload), identity))
        return self.present(identity, current + 1, payload)

    def correct(self, part, operation, value):
        kind, children = part["kind"], part["children"]
        if operation == "label" and kind in ("atom", "binary"):
            labels = LABELS if kind == "atom" else OPERATORS
            if not isinstance(value, str) or value not in labels:
                raise ValueError("Choose a label valid for the selected node.")
            part["value"] = value
        elif operation == "swap" and kind == "frac":
            children["top"], children["bottom"] = children["bottom"], children["top"]
        elif operation == "move-script" and kind == "scripts" and len(children) == 2:
            source = "sub" if "sub" in children else "sup"
            destination = "sup" if source == "sub" else "sub"
            children[destination] = children.pop(source)
        else:
            raise ValueError("This correction does not apply to the selected node.")

    def compare(self, first, second):
        with closing(self.connect()) as connection:
            connection.execute("BEGIN")
            left_revision, left = self.load(connection, first)
            right_revision, right = self.load(connection, second)
        return dict(compare(left["tree"], right["tree"]),
                    revisions=[left_revision, right_revision])
