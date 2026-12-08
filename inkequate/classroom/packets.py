from contextlib import closing
from datetime import datetime, timezone
import json
from uuid import uuid4

from ..boards.review import Conflict
from ..expression.expr import walk
from .criteria import (
    MAX_CARDS, MAX_PACKET_BYTES, checked_text, identity, mark_distribution, read_criteria,
    read_mark, read_slot, summarize,
)


class LessonMissing(LookupError):
    pass


def iso_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Lessons:
    def __init__(self, reviews):
        self.reviews = reviews
        with closing(reviews.connect()) as connection, connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS lesson_packs (id TEXT PRIMARY KEY, revision INTEGER NOT NULL, payload TEXT NOT NULL)"
            )

    def create(self, data):
        title = checked_text(data.get("title"), 72, "Lesson title")
        purpose = checked_text(data.get("purpose", ""), 340, "Lesson goal", optional=True)
        payload = {
            "title": title,
            "purpose": purpose,
            "criteria": read_criteria(data.get("criteria")),
            "cards": [],
            "created": iso_now(),
            "modified": iso_now(),
            "state": "open",
        }
        key = uuid4().hex
        with closing(self.reviews.connect()) as connection, connection:
            connection.execute("INSERT INTO lesson_packs VALUES (?, 1, ?)", (key, self.encode(payload)))
        return self.present(key, 1, payload)

    def encode(self, payload):
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        if len(encoded.encode("utf-8")) > MAX_PACKET_BYTES:
            raise ValueError("The packet has reached its size limit. Keep this board in another packet.")
        return encoded

    def find(self, connection, key):
        identity(key, "lesson identity")
        row = connection.execute("SELECT revision, payload FROM lesson_packs WHERE id=?", (key,)).fetchone()
        if row is None:
            raise LessonMissing("Lesson packet not found.")
        return row[0], json.loads(row[1])

    def bundle(self, key):
        with closing(self.reviews.connect()) as connection:
            return self.find(connection, key)

    def all(self):
        with closing(self.reviews.connect()) as connection:
            rows = connection.execute(
                "SELECT id, revision, payload FROM lesson_packs ORDER BY rowid DESC LIMIT 150")
            return [self.heading(key, revision, json.loads(raw)) for key, revision, raw in rows]

    def heading(self, key, revision, payload):
        keys = ("title", "purpose", "state", "created", "modified")
        return dict({name: payload[name] for name in keys},
                    id=key, revision=revision, summary=summarize(payload))

    def present(self, key, revision, payload):
        cards = []
        for card in payload["cards"]:
            cards.append({
                "id": card["id"], "label": card["label"],
                "board_id": card["board_id"], "board_revision": card["board_revision"],
                "title": card["board"]["title"], "marks": card["marks"],
                "changed": card["changed"], "summary": mark_distribution(payload["criteria"], card["marks"]),
            })
        return dict(self.heading(key, revision, payload), criteria=payload["criteria"], cards=cards)

    def detail(self, key):
        revision, payload = self.bundle(key)
        return self.present(key, revision, payload)

    def find_card(self, payload, value):
        key = identity(value, "card identity")
        for card in payload["cards"]:
            if card["id"] == key:
                return card
        raise LessonMissing("There is no such card in this lesson.")

    def evidence(self, lesson, card_id):
        _, payload = self.bundle(lesson)
        card = self.find_card(payload, card_id)
        return self.reviews.present(card["board_id"], card["board_revision"], card["board"])

    def edit(self, key, edit):
        expected = edit.get("revision")
        if type(expected) is not int or expected < 1:
            raise ValueError("Provide the lesson revision visible on screen.")
        action = edit.get("action")
        with closing(self.reviews.connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            revision, payload = self.find(connection, key)
            if revision != expected:
                raise Conflict("This lesson changed. Reload it before editing.")
            if payload["state"] != "open" and action != "reopen":
                raise Conflict("Reopen the lesson before making changes.")
            if action == "attach":
                self.attach(connection, payload, edit)
            elif action == "mark":
                self.mark(payload, edit)
            elif action == "remove":
                self.remove(payload, edit.get("card"))
            elif action == "close":
                self.close(payload)
            elif action == "reopen":
                if payload["state"] == "open":
                    raise ValueError("This lesson is already open.")
                payload["state"] = "open"
            else:
                raise ValueError("Choose an available lesson action.")
            payload["modified"] = iso_now()
            connection.execute("UPDATE lesson_packs SET revision=?, payload=? WHERE id=?",
                               (revision + 1, self.encode(payload), key))
        return self.present(key, revision + 1, payload)

    def attach(self, connection, payload, edit):
        board_id, expected, label = read_slot(edit)
        revision, board = self.reviews.load(connection, board_id)
        if revision != expected:
            raise Conflict("The saved board no longer matches the selected revision.")
        cards = payload["cards"]
        if len(cards) >= MAX_CARDS:
            raise ValueError(f"Keep at most {MAX_CARDS} board cards in a lesson.")
        if any(card["board_id"] == board_id and card["board_revision"] == revision for card in cards):
            raise ValueError("This board revision is already included.")
        cards.append({"id": uuid4().hex, "label": label, "board_id": board_id, "board_revision": revision,
                      "board": board, "marks": {}, "changed": iso_now()})

    def mark(self, payload, edit):
        card = self.find_card(payload, edit.get("card"))
        criterion = identity(edit.get("criterion"), "criterion")
        if not any(row["id"] == criterion for row in payload["criteria"]):
            raise ValueError("Choose a criterion in this lesson.")
        evidence = {part["id"] for part in walk(card["board"]["tree"])}
        mark = read_mark(edit.get("mark"), evidence)
        if mark:
            card["marks"][criterion] = mark
        else:
            card["marks"].pop(criterion, None)
        card["changed"] = iso_now()

    def remove(self, payload, key):
        selected = self.find_card(payload, key)
        if selected["marks"]:
            raise Conflict("Clear the card's marks before removing it.")
        payload["cards"] = [card for card in payload["cards"] if card["id"] != key]

    def close(self, payload):
        numbers = summarize(payload)
        if not numbers["cards"] or numbers["cards"] != numbers["finished"]:
            raise Conflict("Resolve each criterion on every card before closing the lesson.")
        payload["state"] = "closed"

