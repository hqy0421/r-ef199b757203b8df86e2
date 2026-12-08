"""Identity-bearing expression trees and conservative exact comparison."""

from fractions import Fraction
from uuid import uuid4


LABELS = frozenset("0123456789xy")
OPERATORS = frozenset("+-*")
ROLES = {"atom": (), "binary": ("left", "right"), "frac": ("top", "bottom"),
         "root": ("body",), "scripts": ("base", "sub", "sup")}


def node(kind, *, value=None, ink=(), **children):
    return {"id": uuid4().hex, "kind": kind, "value": value,
            "ink": list(ink), "children": children}


def walk(tree):
    yield tree
    for child in tree["children"].values():
        yield from walk(child)


def subtree_ink(tree):
    return [stroke for part in walk(tree) for stroke in part["ink"]]


def validate(tree, strokes, loose=()):
    ids, seen = set(), set()
    loose_ids = set(loose)

    def visit(part, depth):
        if depth > 36 or part["id"] in ids:
            raise ValueError("Expression nesting or node identity is invalid.")
        ids.add(part["id"])
        kind, value, children = part["kind"], part["value"], part["children"]
        roles = ROLES.get(kind)
        if roles is None or set(children) - set(roles):
            raise ValueError("Expression has invalid roles.")
        if kind == "scripts":
            if "base" not in children or len(children) < 2:
                raise ValueError("Scripts need a base and at least one annotation.")
        elif set(children) != set(roles):
            raise ValueError("Expression is missing an operand.")
        if kind == "atom" and value not in LABELS or kind == "binary" and value not in OPERATORS:
            raise ValueError("Unsupported symbol.")
        if kind not in ("atom", "binary") and value is not None:
            raise ValueError("This structural node cannot contain a label.")
        for stroke in part["ink"]:
            if stroke not in strokes or stroke in seen:
                raise ValueError("A stroke needs exactly one owner in the expression.")
            seen.add(stroke)
        for child in children.values():
            visit(child, depth + 1)

    visit(tree, 0)
    known = set(strokes)
    if loose_ids - known:
        raise ValueError("An annotated unused stroke is not part of the board.")
    if seen & loose_ids:
        raise ValueError("A stroke cannot belong to the new structure and the unused-ink mark at once.")
    if seen | loose_ids != known:
        raise ValueError("Some pen strokes were left out of the expression.")


def signature(part):
    return (part["kind"], part["value"],
            tuple((role, signature(child)) for role, child in sorted(part["children"].items())))


class OutsidePolynomial(ValueError):
    pass


def add(a, b, sign=1):
    result = a.copy()
    for term, coefficient in b.items():
        value = result.get(term, 0) + sign * coefficient
        if value:
            result[term] = value
        else:
            result.pop(term, None)
    if len(result) > 128:
        raise OutsidePolynomial
    return result


def multiply(a, b):
    result = {}
    for first, x in a.items():
        for second, y in b.items():
            term = tuple(sorted(first + second))
            if len(term) > 16:
                raise OutsidePolynomial
            result[term] = result.get(term, 0) + x * y
            if len(result) > 128:
                raise OutsidePolynomial
    return {term: coefficient for term, coefficient in result.items() if coefficient}


def polynomial(part):
    kind, value, children = part["kind"], part["value"], part["children"]
    if kind == "atom":
        if value.isdecimal():
            return {(): Fraction(value)} if value != "0" else {}
        return {(value,): Fraction(1)}
    if kind == "binary":
        left, right = polynomial(children["left"]), polynomial(children["right"])
        if value == "*":
            return multiply(left, right)
        return add(left, right, -1 if value == "-" else 1)
    if kind == "frac":
        top, bottom = polynomial(children["top"]), polynomial(children["bottom"])
        if set(bottom) != {()}:
            raise OutsidePolynomial
        return {term: coefficient / bottom[()] for term, coefficient in top.items()}
    if kind == "scripts" and "sub" not in children:
        exponent = polynomial(children["sup"])
        power = exponent.get((), Fraction(0))
        if set(exponent) - {()} or power.denominator != 1 or not 1 <= power <= 8:
            raise OutsidePolynomial
        base = polynomial(children["base"])
        result = {(): Fraction(1)}
        for _ in range(int(power)):
            result = multiply(result, base)
        return result
    raise OutsidePolynomial


def compare(left, right):
    if signature(left) == signature(right):
        return {"result": "same-structure", "detail": "Same mathematical structure."}
    try:
        first, second = polynomial(left), polynomial(right)
    except OutsidePolynomial:
        return {"result": "unknown", "detail": "Outside the supported polynomial rules."}
    if first == second:
        return {"result": "equivalent", "detail": "Identical exact polynomial coefficients."}
    return {"result": "different", "detail": "The exact polynomial coefficients differ."}
