from collections import Counter

from .rubric import paths_to_parts

PENDING = {"unmarked", "review"}


def filter_kind(kind):
    if kind not in {"any", *PENDING}:
        raise ValueError("Choose which open results to include.")
    return kind


def criteria_filter(available, key):
    if key and key not in available:
        raise ValueError("The selected criterion is not part of this packet.")
    return key


def queue_item(card, criterion, marking, order, path):
    return {
        "key": card["id"] + ":" + criterion["id"],
        "card": card["id"],
        "card_label": card["label"],
        "board_title": card["board"]["title"],
        "board_revision": card["board_revision"],
        "index": order,
        "criterion": criterion["id"],
        "criterion_label": criterion["label"],
        "weight": criterion["weight"],
        "state": marking.get("state", "unmarked"),
        "guide": criterion["guide"],
        "note": marking.get("note", ""),
        "part": path,
    }


def review_queue(lesson, revision, kind, criterion, order):
    kind = filter_kind(kind)
    criteria = {row["id"]: row for row in lesson["criteria"]}
    key = criteria_filter(criteria, criterion)
    if order not in {"packet", "priority"}:
        raise ValueError("Unknown review queue order.")
    work = []
    summary = Counter()
    for index, card in enumerate(lesson["cards"]):
        path = None
        for heading in criteria.values():
            mark = card["marks"].get(heading["id"], {})
            state = mark.get("state", "unmarked")
            if state not in PENDING:
                continue
            summary[state] += 1
            if (kind != "any" and state != kind) or (key and heading["id"] != key):
                continue
            evidence = ""
            if mark.get("node"):
                if path is None:
                    path = paths_to_parts(card["board"]["tree"])
                evidence = path.get(mark["node"], {}).get("path", "")
            work.append(queue_item(card, heading, mark, index, evidence))
    if order == "priority":
        work.sort(key=lambda row: (-row["weight"], row["state"] != "review", row["index"]))
    return {
        "revision": revision,
        "closed": lesson["state"] == "closed",
        "summary": {key: summary[key] for key in sorted(PENDING)},
        "items": work,
    }

