"""Raw pen input, spatial evidence, and small offline shape templates."""

from dataclasses import dataclass
from itertools import pairwise
from math import hypot, isfinite


WIDTH, HEIGHT = 640, 300


@dataclass(frozen=True)
class Box:
    left: float
    top: float
    right: float
    bottom: float

    @property
    def width(self):
        return self.right - self.left

    @property
    def height(self):
        return self.bottom - self.top

    @property
    def x(self):
        return (self.left + self.right) / 2

    @property
    def y(self):
        return (self.top + self.bottom) / 2

    @classmethod
    def covering(cls, boxes):
        return cls(min(b.left for b in boxes), min(b.top for b in boxes),
                   max(b.right for b in boxes), max(b.bottom for b in boxes))


@dataclass(frozen=True)
class Stroke:
    id: str
    points: tuple

    @property
    def box(self):
        return Box(min(x for x, _ in self.points), min(y for _, y in self.points),
                   max(x for x, _ in self.points), max(y for _, y in self.points))

    def record(self):
        return {"id": self.id, "points": self.points}


def read_strokes(rows):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 180:
        raise ValueError("Submit between 1 and 180 pen strokes.")
    result = []
    for index, row in enumerate(rows, 1):
        if not isinstance(row, list) or not 1 <= len(row) <= 500:
            raise ValueError("A stroke must contain 1 to 500 points.")
        for point in row:
            if not isinstance(point, list) or len(point) != 2:
                raise ValueError("Each pen point needs x and y coordinates.")
            for value, limit in zip(point, (WIDTH, HEIGHT)):
                if type(value) not in (int, float) or not (0 <= value <= limit) or not isfinite(value):
                    raise ValueError("Pen point outside the board.")
        result.append(Stroke(f"s{index}", tuple(map(tuple, row))))
    return result


# The points describe original, intentionally simplified pen shapes.
TEMPLATES = {
    "0": [(5,0),(1,2),(0,6),(2,10),(7,10),(10,7),(10,3),(7,0),(5,0)],
    "1": [(2,3),(6,0),(6,10)],
    "2": [(0,2),(3,0),(8,0),(10,2),(9,4),(0,10),(10,10)],
    "3": [(0,0),(10,0),(5,4),(9,5),(10,8),(6,10),(0,9)],
    "4": [(7,0),(0,7),(10,7),(8,7),(8,10)],
    "5": [(10,0),(1,0),(0,5),(7,4),(10,6),(9,9),(5,10),(0,9)],
    "6": [(8,0),(3,2),(0,7),(3,10),(8,10),(10,7),(8,5),(1,6)],
    "7": [(0,0),(10,0),(4,10)],
    "8": [(5,4),(1,2),(4,0),(8,0),(10,2),(7,4),(1,7),(1,9),(5,10),(9,9),(10,7),(5,4)],
    "9": [(9,4),(4,5),(0,3),(2,0),(7,0),(10,3),(8,8),(4,10)],
    "y": [(0,0),(5,5),(9,0),(5,6),(2,10)],
}


def trace(points, box):
    distance = [0.0]
    for (x, y), (u, v) in pairwise(points):
        distance.append(distance[-1] + hypot(u - x, v - y))
    if not distance[-1]:
        return ((0.0, 0.0),) * 17
    result = []
    cursor = 1
    for index in range(17):
        target = index * distance[-1] / 16
        while cursor < len(points) - 1 and distance[cursor] <= target:
            cursor += 1
        start, end = points[cursor - 1], points[cursor]
        span = distance[cursor] - distance[cursor - 1]
        ratio = (target - distance[cursor - 1]) / span if span else 0
        px = start[0] + ratio * (end[0] - start[0])
        py = start[1] + ratio * (end[1] - start[1])
        result.append(((px - box.left) / max(1, box.width),
                       (py - box.top) / max(1, box.height)))
    return tuple(result)


MODELS = {label: trace(points, Stroke("", points).box) for label, points in TEMPLATES.items()}


def shape(stroke):
    box = stroke.box
    if max(box.width, box.height) < 5:
        return "*"
    if box.height <= max(2, box.width * 0.13) and box.width >= 7:
        return "-"
    if box.width <= max(2, box.height * 0.15) and box.height >= 7:
        return "1"
    # The checkmark must turn upward before joining a long, high roof.
    for points in (stroke.points, stroke.points[::-1]):
        if len(points) >= 4 and box.width >= 16 and box.height >= 10:
            x0, y0 = points[0]
            x1, y1 = points[-2]
            x2, y2 = points[-1]
            if (x1 - x0 <= box.width * .65 and x2 - x1 >= box.width * .35
                    and abs(y2 - y1) <= box.height * .15
                    and y1 <= box.top + box.height * .2
                    and max(y for _, y in points[1:-2]) - y0 >= box.height * .25):
                return "root"
    sample = trace(stroke.points, box)
    def score(model):
        return min(sum(hypot(a - x, b - y) for (a, b), (x, y) in zip(order, model)) / len(sample)
                   for order in (sample, sample[::-1]))
    label = min(MODELS, key=lambda key: score(MODELS[key]))
    return label if score(MODELS[label]) <= .25 else None


def crossing(first, second):
    """Two straight, comparably sized, crossing strokes form x or +."""
    a, b = first.box, second.box
    if not (a.left - 1 <= b.x <= a.right + 1 and b.left - 1 <= a.x <= b.right + 1
            and a.top - 1 <= b.y <= a.bottom + 1 and b.top - 1 <= a.y <= b.bottom + 1):
        return None
    lengths = []
    vectors = []
    for stroke in (first, second):
        start, end = stroke.points[0], stroke.points[-1]
        dx, dy = end[0] - start[0], end[1] - start[1]
        length = hypot(dx, dy)
        path = sum(hypot(x - u, y - v) for (x, y), (u, v) in pairwise(stroke.points))
        if length < 7 or path > length * 1.14:
            return None
        vectors.append((dx / length, dy / length))
        lengths.append(length)
    if min(lengths) / max(lengths) < .58:
        return None
    (dx, dy), (ux, uy) = vectors
    if abs(dx * ux + dy * uy) > .40:
        return None
    if (abs(dx) < .26 and abs(uy) < .26) or (abs(ux) < .26 and abs(dy) < .26):
        return "+"
    if min(abs(dx), abs(dy), abs(ux), abs(uy)) > .35:
        return "x"
    return None
