"""Recursive SVG layout with an addressable group for every mathematical node."""

from dataclasses import dataclass
from html import escape


@dataclass(frozen=True)
class Tile:
    width: float
    above: float
    below: float
    markup: str


def put(tile, x, y, scale=1):
    return f'<g transform="translate({x:g} {y:g}) scale({scale:g})">{tile.markup}</g>'


def line(x1, y1, x2, y2):
    return f'<path d="M{x1:g},{y1:g} L{x2:g},{y2:g}" fill="none" stroke="currentColor" stroke-width="1.8"/>'


def text(value, x=0):
    return f'<text x="{x:g}" y="0" font-size="25">{escape(value)}</text>'


def tile_for(part):
    kind = part["kind"]
    children = {role: tile_for(child) for role, child in part["children"].items()}
    if kind == "atom":
        width, above, below, markup = 17, 22, 5, text(part["value"], 1)
    elif kind == "binary":
        left, right = children["left"], children["right"]
        width = left.width + 30 + right.width
        above, below = max(left.above, right.above, 22), max(left.below, right.below, 5)
        label = {"*": "·", "-": "−", "+": "+"}[part["value"]]
        markup = put(left, 0, 0) + text(label, left.width + 7) + put(right, left.width + 30, 0)
    elif kind == "frac":
        top, bottom = children["top"], children["bottom"]
        width = max(top.width, bottom.width) + 14
        top_y, bottom_y = -12 - top.below, bottom.above + 1
        above, below = -top_y + top.above, bottom_y + bottom.below
        markup = (line(1, -7, width - 1, -7)
                  + put(top, (width - top.width) / 2, top_y)
                  + put(bottom, (width - bottom.width) / 2, bottom_y))
    elif kind == "root":
        body = children["body"]
        width, above, below = body.width + 23, body.above + 6, body.below
        roof = -above + 2
        markup = (f'<path d="M1,-8 L6,-8 L10,{below:g} L17,{roof:g} H{width:g}" '
                  'fill="none" stroke="currentColor" stroke-width="1.8"/>'
                  + put(body, 20, 0))
    else:
        base = children["base"]
        width, above, below = base.width, base.above, base.below
        markup = put(base, 0, 0)
        for role, y in (("sup", -max(13, base.above * .68)), ("sub", max(11, base.below + 8))):
            if role in children:
                script = children[role]
                width = max(width, base.width + 2 + .64 * script.width)
                above = max(above, -y + .64 * script.above)
                below = max(below, y + .64 * script.below)
                markup += put(script, base.width + 2, y, .64)
    identity = escape(part["id"], quote=True)
    hit = (f'<rect x="0" y="{-above:g}" width="{width:g}" height="{above + below:g}" '
           'fill="transparent" class="node-hit"/>')
    return Tile(width, above, below, f'<g data-node="{identity}">{hit}{markup}</g>')


def render(tree):
    tile = tile_for(tree)
    width, height = tile.width + 24, tile.above + tile.below + 24
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:g} {height:g}" '
            'role="img" aria-label="Typeset expression" font-family="serif">'
            + put(tile, 12, tile.above + 12) + '</svg>')
