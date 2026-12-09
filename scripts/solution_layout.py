import math
import random
from collections import defaultdict
from typing import Any


SPACING = 240
NODE_HALF_WIDTH = 70
NODE_HALF_HEIGHT = 78
ARROW_INSET = 86


def _intersects(a: tuple[float, float], b: tuple[float, float],
                c: tuple[float, float], d: tuple[float, float]) -> bool:
    def cross(p: tuple[float, float], q: tuple[float, float],
              r: tuple[float, float]) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    ab_c, ab_d = cross(a, b, c), cross(a, b, d)
    cd_a, cd_b = cross(c, d, a), cross(c, d, b)
    if ab_c * ab_d < 0 and cd_a * cd_b < 0:
        return True

    def on_segment(p: tuple[float, float], q: tuple[float, float],
                   r: tuple[float, float], orientation: float) -> bool:
        return (
            abs(orientation) < 1e-8
            and min(p[0], q[0]) <= r[0] <= max(p[0], q[0])
            and min(p[1], q[1]) <= r[1] <= max(p[1], q[1])
        )

    return (
        on_segment(a, b, c, ab_c) or on_segment(a, b, d, ab_d)
        or on_segment(c, d, a, cd_a) or on_segment(c, d, b, cd_b)
    )


def _hits_node(a: tuple[float, float], b: tuple[float, float],
               center: tuple[float, float]) -> bool:
    x, y = center
    if (max(a[0], b[0]) < x - NODE_HALF_WIDTH or min(a[0], b[0]) > x + NODE_HALF_WIDTH
            or max(a[1], b[1]) < y - NODE_HALF_HEIGHT or min(a[1], b[1]) > y + NODE_HALF_HEIGHT):
        return False
    corners = [
        (x - NODE_HALF_WIDTH, y - NODE_HALF_HEIGHT),
        (x + NODE_HALF_WIDTH, y - NODE_HALF_HEIGHT),
        (x + NODE_HALF_WIDTH, y + NODE_HALF_HEIGHT),
        (x - NODE_HALF_WIDTH, y + NODE_HALF_HEIGHT),
    ]
    return (
        any(abs(p[0] - x) < NODE_HALF_WIDTH and abs(p[1] - y) < NODE_HALF_HEIGHT for p in (a, b))
        or any(_intersects(a, b, corners[i], corners[(i + 1) % 4]) for i in range(4))
    )


def _path(source: tuple[float, float], target: tuple[float, float],
          offset: float) -> list[tuple[float, float]]:
    dx, dy = target[0] - source[0], target[1] - source[1]
    distance = math.hypot(dx, dy)
    ux, uy = dx / distance, dy / distance
    start = (source[0] + ux * ARROW_INSET, source[1] + uy * ARROW_INSET)
    end = (target[0] - ux * ARROW_INSET, target[1] - uy * ARROW_INSET)
    if not offset:
        return [start, end]
    control = ((start[0] + end[0]) / 2 - uy * offset,
               (start[1] + end[1]) / 2 + ux * offset)
    return [
        (
            (1 - t) ** 2 * start[0] + 2 * (1 - t) * t * control[0] + t ** 2 * end[0],
            (1 - t) ** 2 * start[1] + 2 * (1 - t) * t * control[1] + t ** 2 * end[1],
        )
        for t in (i / 6 for i in range(7))
    ]


def _layout_cost(
    positions: dict[str, tuple[float, float]],
    edges: list[tuple[str, str, float]],
) -> float:
    paths = [(source, target, _path(positions[source], positions[target], offset))
             for source, target, offset in edges]
    intersections = 0
    for index, (source, target, path) in enumerate(paths):
        segments = list(zip(path, path[1:]))
        for node_id, position in positions.items():
            if node_id not in (source, target) and any(
                _hits_node(a, b, position) for a, b in segments
            ):
                intersections += 1
        for other_source, other_target, other_path in paths[:index]:
            if {source, target} == {other_source, other_target}:
                continue
            if any(_intersects(a, b, c, d) for a, b in segments
                   for c, d in zip(other_path, other_path[1:])):
                intersections += 1
    length = sum(math.dist(positions[source], positions[target]) / SPACING
                 for source, target, _ in edges)
    return intersections * 100 + length


def solution_layout(
    node_ids: list[str], links: list[dict[str, Any]], option_groups: list[dict[str, Any]]
) -> dict[str, dict[str, float]]:
    if not node_ids:
        return {}
    selected = {group["proposals"][0] for group in option_groups}
    active = [
        link for link in links
        if any(set(reference["requires"]) <= selected for reference in link["references"])
    ]
    active.sort(key=lambda link: (link["source"], link["target"], link["type"]))
    pairs: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    degree = dict.fromkeys(node_ids, 0)
    for link in active:
        pairs[tuple(sorted((link["source"], link["target"])))].append(link)
        degree[link["source"]] += 1
        degree[link["target"]] += 1
    edges = []
    for pair_links in pairs.values():
        pair_links.sort(key=lambda link: link["type"])
        for index, link in enumerate(pair_links):
            direction = 1 if link["source"] < link["target"] else -1
            offset = (index - (len(pair_links) - 1) / 2) * 34 * direction
            edges.append((link["source"], link["target"], offset))

    columns = math.ceil(math.sqrt(len(node_ids) * 1.25))
    rows = math.ceil((len(node_ids) + max(2, len(node_ids) // 5)) / columns)
    slots = sorted(
        ((x * SPACING, y * SPACING) for y in range(rows) for x in range(columns)),
        key=lambda p: (
            (p[0] - (columns - 1) * SPACING / 2) ** 2
            + (p[1] - (rows - 1) * SPACING / 2) ** 2,
            p[1], p[0],
        ),
    )
    occupants: list[str | None] = sorted(node_ids, key=lambda node_id: (-degree[node_id], node_id))
    occupants.extend([None] * (len(slots) - len(occupants)))
    positions = {node_id: slots[i] for i, node_id in enumerate(occupants) if node_id is not None}
    if edges:
        rng = random.Random(0)
        cost = best_cost = _layout_cost(positions, edges)
        best = positions.copy()
        work = max(1, len(edges) ** 2 + len(edges) * len(node_ids))
        iterations = max(1, min(6000, 4_000_000 // work))
        for iteration in range(iterations):
            first = rng.randrange(len(slots))
            second = rng.randrange(len(slots) - 1)
            if second >= first:
                second += 1
            a, b = occupants[first], occupants[second]
            if a is None and b is None:
                continue
            if a is not None:
                positions[a] = slots[second]
            if b is not None:
                positions[b] = slots[first]
            next_cost = _layout_cost(positions, edges)
            temperature = 40 * (1 - iteration / iterations) ** 2 + 0.05
            if next_cost <= cost or rng.random() < math.exp((cost - next_cost) / temperature):
                occupants[first], occupants[second] = b, a
                cost = next_cost
                if cost < best_cost:
                    best_cost, best = cost, positions.copy()
            else:
                if a is not None:
                    positions[a] = slots[first]
                if b is not None:
                    positions[b] = slots[second]
        positions = best

    center_x = sum(position[0] for position in positions.values()) / len(positions)
    center_y = sum(position[1] for position in positions.values()) / len(positions)
    return {
        node_id: {"x": position[0] - center_x, "y": position[1] - center_y}
        for node_id, position in positions.items()
    }
