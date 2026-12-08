from itertools import combinations

from ..expression.expr import compare, signature

RESULTS = ("same-structure", "equivalent", "different", "unknown")


def headings(card):
    return {"id": card["id"], "label": card["label"], "title": card["board"]["title"],
            "board_revision": card["board_revision"]}


def structure_sets(cards):
    by_structure = {}
    for card in cards:
        key = signature(card["board"]["tree"])
        by_structure.setdefault(key, []).append(headings(card))
    return list(by_structure.values())


def classify(cards):
    totals = dict.fromkeys(RESULTS, 0)
    pairs = []
    for left, right in combinations(cards, 2):
        result = compare(left["board"]["tree"], right["board"]["tree"])
        totals[result["result"]] += 1
        pairs.append(dict(result, left=headings(left), right=headings(right)))
    return totals, pairs


def variants(lesson, revision):
    cards = lesson["cards"]
    totals, pairs = classify(cards)
    groups = structure_sets(cards)
    linked = [row for row in pairs if row["result"] == "equivalent"]
    distinct = {group[0]["id"] for group in groups}
    return {
        "lesson": lesson["title"],
        "revision": revision,
        "totals": totals,
        "pairs": pairs,
        "structures": [{"representative": group[0]["id"], "members": group} for group in groups],
        "different_structure_equivalences": len(linked),
        "distinct_structures": len(distinct),
    }

