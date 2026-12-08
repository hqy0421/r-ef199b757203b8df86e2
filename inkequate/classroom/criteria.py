from string import ascii_letters, digits

MAX_CARDS = 18
MAX_CRITERIA = 8
MAX_PACKET_BYTES = 4 * 1024 * 1024
MARKS = {"unmarked", "met", "review", "not_applicable"}


def checked_text(value, size, label, *, optional=False):
    if not isinstance(value, str):
        raise ValueError(f"{label} needs to be written as text.")
    text = value.strip()
    if (not optional and not text) or len(text) > size:
        raise ValueError(f"{label} must have {'up to' if optional else '1 to'} {size} characters.")
    if any(ord(char) < 32 and char not in "\n\t" for char in text):
        raise ValueError(f"{label} has an unsupported control character.")
    return text


def identity(value, label):
    allowed = ascii_letters + digits + "-_"
    if not isinstance(value, str) or not 1 <= len(value) <= 64 or any(c not in allowed for c in value):
        raise ValueError(f"Invalid {label}.")
    return value


def read_criteria(rows):
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_CRITERIA:
        raise ValueError(f"Provide 1 to {MAX_CRITERIA} distinct criteria.")
    items, used = [], set()
    for i, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            raise ValueError("Each criterion needs a label and its importance.")
        label = checked_text(row.get("label"), 48, "Criterion name")
        hint = checked_text(row.get("guide", ""), 240, "Criterion guide", optional=True)
        weight = row.get("weight")
        if type(weight) is not int or not 1 <= weight <= 4:
            raise ValueError("Criterion importance must be a number from 1 to 4.")
        comparable = " ".join(label.casefold().split())
        if comparable in used:
            raise ValueError(f"The criterion “{label}” repeats another heading.")
        used.add(comparable)
        items.append({"id": f"c{i}", "label": label, "guide": hint, "weight": weight})
    return items


def read_slot(data):
    if not isinstance(data, dict):
        raise ValueError("Choose a saved board first.")
    rev = data.get("board_revision")
    if type(rev) is not int or rev < 1:
        raise ValueError("Choose the saved board revision you want to place.")
    return identity(data.get("board"), "board identity"), rev, checked_text(data.get("label"), 70, "Card title")


def read_mark(data, evidence):
    if not isinstance(data, dict):
        raise ValueError("Invalid criterion mark.")
    state = data.get("state")
    if not isinstance(state, str) or state not in MARKS:
        raise ValueError("Choose a valid marking result.")
    node = data.get("node")
    if node is not None and (not isinstance(node, str) or node not in evidence):
        raise ValueError("The evidence belongs to another board or revision.")
    text = checked_text(data.get("note", ""), 260, "Mark note", optional=True)
    if state == "unmarked":
        if text or node:
            raise ValueError("Clear the explanation and evidence before removing a result.")
        return None
    if state == "review" and not text:
        raise ValueError("Explain what needs further review.")
    return {"state": state, "node": node, "note": text}


def mark_distribution(criteria, marks):
    totals = {state: 0 for state in sorted(MARKS)}
    eligible = met = 0
    for row in criteria:
        state = marks.get(row["id"], {}).get("state", "unmarked")
        totals[state] += 1
        if state in {"review", "met"}:
            eligible += row["weight"]
        if state == "met":
            met += row["weight"]
    return {"counts": totals, "applicable_weight": eligible, "met_weight": met,
            "complete": totals["unmarked"] == 0}


def summarize(lesson):
    cards = lesson["cards"]
    all_totals = {state: 0 for state in sorted(MARKS)}
    cleared = met = eligible = 0
    for card in cards:
        report = mark_distribution(lesson["criteria"], card["marks"])
        cleared += report["complete"]
        met += report["met_weight"]
        eligible += report["applicable_weight"]
        for key, value in report["counts"].items():
            all_totals[key] += value
    return {"cards": len(cards), "finished": cleared, "criteria": len(lesson["criteria"]),
            "met_weight": met, "applicable_weight": eligible, "counts": all_totals}

