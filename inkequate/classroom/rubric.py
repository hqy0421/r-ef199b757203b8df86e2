from html import escape

from ..recognition.ink import HEIGHT, WIDTH

ROLE = {"top": "numerator", "bottom": "denominator", "sup": "superscript",
        "sub": "subscript", "body": "radicand", "left": "left operand",
        "right": "right operand", "base": "base"}


def paths_to_parts(root):
    result = {}
    def visit(node, path, depth):
        result[node["id"]] = {"path": path, "kind": node["kind"], "depth": depth}
        for role, child in node["children"].items():
            visit(child, path + " / " + ROLE.get(role, role), depth + 1)
    visit(root, "Expression", 0)
    return result


def render_ink(records, selected, loose=()):
    loose_ids = set(loose)
    brush = ["<svg viewBox='0 0 {} {}' role='img' aria-label='Original ink' xmlns='http://www.w3.org/2000/svg'>".format(
        WIDTH, HEIGHT,
    )]
    for record in records:
        points = record["points"]
        if len(points) == 1:
            x, y = points[0]
            points = [points[0], (x + .12, y)]
        coords = " ".join(f"{float(point[0]):g},{float(point[1]):g}" for point in points)
        if record["id"] in selected:
            cls = "ink-segment ink-accent"
        elif record["id"] in loose_ids:
            cls = "ink-segment ink-loose"
        else:
            cls = "ink-segment"
        identity = escape(record["id"], quote=True)
        brush.append(f"<polyline class='{cls}' points='{coords}' data-stroke='{identity}'/>")
    brush.append("</svg>")
    return "".join(brush)


def rubric_evidence(board):
    paths = paths_to_parts(board["tree"])
    return dict(board, part_paths=paths)

