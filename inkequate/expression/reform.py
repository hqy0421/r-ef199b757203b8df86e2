"""Selection-local re-formation of an expression from the board's own strokes.

The whole-board suggestion pass uses conservative, absolute geometry thresholds
(for instance a fraction bar must be at least 23 units wide). A teacher who
finds one wrongly read sub-expression should be able to rebuild just that
selection from the strokes already on the board: a compact stacked arrangement
whose bar the global pass mistook for a minus line becomes a fraction here.

The pass reuses the same pen-shape and crossing evidence as the adapter, but
judges a horizontal stroke against the glyphs stacked around it with
selection-relative proportions. Ownership stays exclusive: strokes consumed by
the rebuilt tree are owned by its nodes; every other selected stroke is
returned as *loose* ink that stays on the original board annotated and is
never assigned to the new structure or to neighbouring parts.
"""

from dataclasses import dataclass

from ..recognition.ink import Box, Stroke, crossing, shape
from ..recognition.suggest import Mark, parse
from .expr import node, validate


class ReformError(ValueError):
    """The selected strokes cannot be rebuilt into a supported structure."""


@dataclass(frozen=True)
class ReformResult:
    tree: dict
    loose: tuple[str, ...]
    structure: str


def _stroke_objects(records):
    return [Stroke(record["id"], tuple(tuple(point) for point in record["points"]))
            for record in records]


def _lenient_recognize(strokes):
    """Return marks like recognition.recognize, but keep unreadable strokes aside."""
    marks, used = [], set()
    for index, first in enumerate(strokes):
        if first.id in used:
            continue
        for second in strokes[index + 1:]:
            if second.id in used:
                continue
            label = crossing(first, second)
            if label:
                marks.append(Mark(Box.covering([first.box, second.box]), label,
                                  (first.id, second.id)))
                used.update((first.id, second.id))
                break
        else:
            label = shape(first)
            if label is not None:
                marks.append(Mark(first.box, label, (first.id,)))
                used.add(first.id)
    return marks


def _mark_ink(marks):
    return [stroke_id for mark in marks for stroke_id in mark.ink]


def _fraction_from_bar(marks):
    """Rebuild a fraction around a horizontal bar with ink clearly above/below.

    The bar width threshold is relative to the arrangement instead of the
    global 23-unit cutoff, so a small inner fraction (the typical "one piece
    inside the fraction is wrong" case) is recognised. A genuine inline line
    fails the strict above/below separation and returns ``None``.
    """
    bars = [mark for mark in marks if mark.label == "-" and mark.box.width >= 7]
    for bar in sorted(bars, key=lambda mark: (-mark.box.width, mark.box.left, mark.box.top)):
        rest = [mark for mark in marks if mark is not bar]
        pad = max(4.0, bar.box.width * 0.18)
        y_tolerance = bar.box.width * 1.6 + 20.0
        near = [mark for mark in rest
                if bar.box.left - pad <= mark.box.x <= bar.box.right + pad
                and abs(mark.box.y - bar.box.y) <= y_tolerance]
        top = [mark for mark in near if mark.box.bottom <= bar.box.y - 1.5]
        bottom = [mark for mark in near if mark.box.top >= bar.box.y + 1.5]
        if not top or not bottom:
            continue
        top.sort(key=lambda mark: (mark.box.left, mark.box.top))
        bottom.sort(key=lambda mark: (mark.box.left, mark.box.top))
        try:
            top_tree = parse(top)
            bottom_tree = parse(bottom)
        except ValueError:
            continue
        tree = node("frac", ink=bar.ink, top=top_tree, bottom=bottom_tree)
        used_marks = [bar, *top, *bottom]
        validate(tree, set(_mark_ink(used_marks)))
        return tree, used_marks
    return None


def rebuild_selection(records):
    """Rebuild one selected sub-expression.

    ``records`` are the board's raw stroke records in board order for exactly
    the strokes owned by the selected subtree. Returns a :class:`ReformResult`
    whose tree owns the consumed strokes and whose ``loose`` tuple lists the
    selected strokes left annotated on the board.
    """
    if not isinstance(records, list) or not records:
        raise ReformError("Choose a sub-expression that has pen strokes to re-form.")
    strokes = _stroke_objects(records)
    order = [record["id"] for record in records]
    marks = _lenient_recognize(strokes)

    fraction = _fraction_from_bar(marks)
    if fraction is not None:
        tree, used_marks = fraction
        used = set(_mark_ink(used_marks))
        validate(tree, used)
        loose = tuple(stroke_id for stroke_id in order if stroke_id not in used)
        return ReformResult(tree=tree, loose=loose, structure="frac")

    # No stacked fraction: re-run the ordinary parser on the readable marks.
    # Strokes it cannot read or place are returned as loose annotated ink.
    if marks:
        try:
            tree = parse(marks)
            validate(tree, set(_mark_ink(marks)))
        except ValueError:
            tree = None
        if tree is not None:
            used = set(_mark_ink(marks))
            loose = tuple(stroke_id for stroke_id in order if stroke_id not in used)
            return ReformResult(tree=tree, loose=loose, structure=tree["kind"])

    raise ReformError(
        "The selected strokes do not show a structure that can be rebuilt. "
        "Include the bar with operands stacked above and below it, or keep the "
        "selection to a clear line of glyphs.")
