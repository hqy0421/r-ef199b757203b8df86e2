import csv
from html import escape
from io import StringIO

from ..expression.expr import walk
from ..expression.layout import render
from .criteria import mark_distribution, summarize
from collections import Counter
from .rubric import paths_to_parts, render_ink

NAME = {
    "unmarked": "Unmarked", "met": "Meets criterion",
    "review": "Needs review", "not_applicable": "Not applicable",
}
PRINT_STYLE = """
:root { background: #edf3f2; color: #26343a; font: 16px/1.5 system-ui, sans-serif; }
body { margin: auto; padding: 1.2rem; max-width: 72rem; }
h1,h2,h3,p { margin: 0 0 .65rem; }
article,header { background: white; border: 1px solid #c3d4d3; margin-bottom: .8rem; border-radius: .5rem; padding: 1rem; }
.paired { display: grid; grid-template-columns: repeat(auto-fit,minmax(15rem,1fr)); gap: 1rem; margin: .6rem 0; }
figure { margin: 0; padding: .6rem; border: 1px solid #c9d7db; }
figure svg { width: 100%; height: 9rem; display: block; }
table { width: 100%; border-collapse: collapse; text-align: left; }
td,th { border-bottom: 1px solid #d9e1e4; padding: .25rem .55rem; vertical-align: top; }
td p { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; }
.ink-segment { fill: none; stroke: #283c4c; stroke-width: 2.3; stroke-linecap: round; stroke-linejoin: round; }
.ink-accent { stroke: #a15b1c; stroke-width: 3.2; }
.ink-loose { stroke: #b06a2b; stroke-width: 2.6; stroke-dasharray: 5 3; }
aside { margin-block: 1rem; }
@media print { :root { background: white; } body { padding: 0; } article { break-inside: avoid; } nav { display: none; } }
"""


def csv_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "@", "+", "-")):
        return "'" + value
    return value


def csv_report(lesson, revision):
    target = StringIO(newline="")
    write = csv.writer(target)
    write.writerow([
        "lesson", "lesson_revision", "lesson_state", "card", "board", "board_revision",
        "criterion", "importance", "result", "evidence_role", "note",
    ])
    for card in lesson["cards"]:
        path = paths_to_parts(card["board"]["tree"])
        for criterion in lesson["criteria"]:
            mark = card["marks"].get(criterion["id"], {})
            write.writerow(csv_cell(value) for value in [
                lesson["title"], revision, lesson["state"], card["label"], card["board_id"],
                card["board_revision"], criterion["label"], criterion["weight"],
                mark.get("state", "unmarked"), path.get(mark.get("node"), {}).get("path", ""),
                mark.get("note", ""),
            ])
    return target.getvalue().encode("utf-8-sig")


def placement(card):
    return f"Board: {escape(card['board']['title'])} · revision {card['board_revision']}"


def mark_table(card, criteria, paths):
    table = [
        "<table><thead><tr><th scope='col'>Criterion</th><th scope='col'>Status</th>"
        "<th scope='col'>Evidence and note</th></tr></thead><tbody>"
    ]
    for criterion in criteria:
        mark = card["marks"].get(criterion["id"], {})
        result = NAME[mark.get("state", "unmarked")]
        evidence = paths.get(mark.get("node"), {}).get("path", "")
        note = mark.get("note", "")
        table.append(f"<tr><th scope='row'>{escape(criterion['label'])}</th><td>{result}</td><td>")
        if evidence:
            table.append(f"<strong>{escape(evidence)}</strong>")
        if note:
            table.append(f"<p>{escape(note)}</p>")
        table.append("</td></tr>")
    table.append("</tbody></table>")
    return "".join(table)


def board_card(card, criteria, position):
    board = card["board"]
    paths = paths_to_parts(board["tree"])
    verified = mark_distribution(criteria, card["marks"])
    strokes = set()
    if card["marks"]:
        selected = {row["node"] for row in card["marks"].values() if row.get("node")}
        for part in walk(board["tree"]):
            if part["id"] in selected:
                for member in walk(part):
                    strokes.update(member["ink"])
    return "".join([
        f"<article id='paper-{position}'><h2>{escape(card['label'])}</h2>",
        f"<p>{placement(card)} · {verified['counts']['unmarked']} without a mark</p>",
        "<div class='paired'>",
        "<figure><figcaption>Original pen strokes</figcaption>",
        render_ink(board["strokes"], strokes, board.get("loose", [])), "</figure>",
        "<figure><figcaption>Reviewed expression</figcaption>",
        render(board["tree"]), "</figure></div>",
        mark_table(card, criteria, paths), "</article>",
    ])


def outline(cards):
    if not cards:
        return "<p>No board cards have been attached.</p>"
    items = [f"<li><a href='#paper-{i}'>{escape(card['label'])}</a></li>"
             for i, card in enumerate(cards, start=1)]
    return "<nav aria-label='Board cards'><ol>" + "".join(items) + "</ol></nav>"


def html_report(lesson, revision):
    title = escape(lesson["title"])
    state = escape(lesson["state"])
    numbers = summarize(lesson)
    parts = [
        "<!doctype html><html lang='en'><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width,initial-scale=1'>",
        "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; style-src 'unsafe-inline'\">",
        f"<title>{title} · InkEquate lesson</title><style>{PRINT_STYLE}</style><body>",
        f"<header><h1>{title}</h1><p>{state.capitalize()} · lesson revision {revision}</p>",
        f"<p>{numbers['finished']} of {numbers['cards']} marked · {numbers['criteria']} criteria</p>",
    ]
    if lesson["purpose"]:
        parts.append(f"<p>{escape(lesson['purpose'])}</p>")
    parts.append(outline(lesson["cards"]))
    parts.append("</header><main>")
    for position, card in enumerate(lesson["cards"], start=1):
        parts.append(board_card(card, lesson["criteria"], position))
    parts.append("</main></body></html>")
    return "\n".join(parts).encode("utf-8")



def criteria_sheet(lesson, revision):
    sheet = StringIO(newline="")
    write = csv.writer(sheet)
    write.writerow([
        "lesson", "revision", "criterion", "importance", "boards", "unmarked",
        "meets_criterion", "needs_review", "inapplicable", "applicable_weight", "met_weight",
    ])
    for criterion in lesson["criteria"]:
        counts = Counter(card["marks"].get(criterion["id"], {}).get("state", "unmarked")
                         for card in lesson["cards"])
        weight = criterion["weight"]
        write.writerow(csv_cell(value) for value in (
            lesson["title"], revision, criterion["label"], weight, len(lesson["cards"]),
            counts["unmarked"], counts["met"], counts["review"], counts["not_applicable"],
            (counts["review"] + counts["met"]) * weight, counts["met"] * weight,
        ))
    return sheet.getvalue().encode("utf-8-sig")
