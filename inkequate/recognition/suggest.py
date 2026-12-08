"""Geometry-based offline suggestions. Other adapters may return the same AST contract."""

from dataclasses import dataclass

from ..expression.expr import node, validate
from .ink import Box, crossing, shape


class SuggestionError(ValueError):
    pass


@dataclass(frozen=True, eq=False)
class Mark:
    box: Box
    label: str | None
    ink: tuple
    tree: dict | None = None


def recognize(strokes):
    marks, used = [], set()
    for index, first in enumerate(strokes):
        if first.id in used:
            continue
        for second in strokes[index + 1:]:
            if second.id in used:
                continue
            label = crossing(first, second)
            if label:
                ids = (first.id, second.id)
                marks.append(Mark(Box.covering([first.box, second.box]), label, ids))
                used.update(ids)
                break
        else:
            label = shape(first)
            if label is None:
                raise SuggestionError(f"Could not identify pen stroke {first.id}.")
            marks.append(Mark(first.box, label, (first.id,)))
            used.add(first.id)
    return marks


def regions(mark, rest):
    box = mark.box
    if mark.label == "-" and box.width >= 23:
        candidates = [item for item in rest if box.left <= item.box.x <= box.right
                      and abs(item.box.y - box.y) <= box.width * 1.2]
        top = [item for item in candidates if item.box.bottom <= box.y - 2]
        bottom = [item for item in candidates if item.box.top >= box.y + 2]
        if top and bottom:
            return "frac", {"top": top, "bottom": bottom}
    if mark.label == "root":
        body = [item for item in rest if box.left + box.width * .25 <= item.box.x <= box.right
                and box.top + 2 <= item.box.y <= box.bottom + max(8, box.height * .45)]
        if not body:
            raise SuggestionError(f"The root at {mark.ink[0]} has no radicand under its roof.")
        return "root", {"body": body}
    return None


def structural_units(marks, depth):
    remaining = marks.copy()
    collapsed = []
    # Work outside-in so bars inside radicands and numerators are parsed recursively.
    for mark in sorted(marks, key=lambda item: -item.box.width):
        if mark not in remaining:
            continue
        structure = regions(mark, [item for item in remaining if item is not mark])
        if structure is None:
            continue
        kind, groups = structure
        parts = {role: parse(items, depth + 1) for role, items in groups.items()}
        members = {mark, *(item for items in groups.values() for item in items)}
        collapsed.append(Mark(Box.covering([item.box for item in members]), None, (),
                              node(kind, ink=mark.ink, **parts)))
        remaining = [item for item in remaining if item not in members]
    return sorted(remaining + collapsed, key=lambda item: (item.box.left, item.box.top))


def is_operator(mark):
    return mark.tree is None and mark.label in ("+", "-", "*")


def operand(mark):
    if mark.tree:
        return mark.tree
    if is_operator(mark):
        raise SuggestionError(f"Operator {mark.ink[0]} needs both operands.")
    return node("atom", value=mark.label, ink=mark.ink)


def attach_scripts(units):
    tokens = []
    offset = 0
    while offset < len(units):
        base = units[offset]
        offset += 1
        if is_operator(base):
            tokens.append(base)
            continue
        operands = {"base": operand(base)}
        box = base.box
        limit = max(17, min(34, box.height * .85))
        for _ in range(2):
            if offset >= len(units):
                break
            attached = units[offset]
            shift = attached.box.y - box.y
            if (is_operator(attached) or abs(shift) < max(9, box.height * .33)
                    or attached.box.height > max(13, box.height * .74)
                    or not box.right - 4 <= attached.box.left <= box.right + limit):
                break
            role = "sub" if shift > 0 else "sup"
            if role in operands:
                break
            operands[role] = operand(attached)
            offset += 1
        tokens.append(node("scripts", **operands) if len(operands) > 1 else operands["base"])
    return tokens


def parse(marks, depth=0):
    if not marks or depth > 14:
        raise SuggestionError("Expression is empty or too deeply nested.")
    tokens = attach_scripts(structural_units(marks, depth))
    terms = []
    operators = []
    precedence = {"+": 1, "-": 1, "*": 2}

    def reduce_last():
        op = operators.pop()
        right, left = terms.pop(), terms.pop()
        terms.append(node("binary", value=op.label, ink=op.ink, left=left, right=right))

    for index, token in enumerate(tokens):
        if index % 2 == 0:
            if isinstance(token, Mark):
                raise SuggestionError("An infix operator needs a left and right operand.")
            terms.append(token)
        else:
            if not isinstance(token, Mark):
                raise SuggestionError("Adjacent main-line symbols need an explicit operator (use a dot for multiplication).")
            while operators and precedence[operators[-1].label] >= precedence[token.label]:
                reduce_last()
            operators.append(token)
    if len(tokens) % 2 == 0:
        raise SuggestionError("The last operator needs a right operand.")
    while operators:
        reduce_last()
    return terms[0]


class OfflineSuggester:
    name = "Geometry + pen templates"

    def suggest(self, strokes):
        tree = parse(recognize(strokes))
        validate(tree, {stroke.id for stroke in strokes})
        return tree
