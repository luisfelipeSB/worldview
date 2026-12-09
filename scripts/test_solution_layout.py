import math
import unittest

from solution_layout import _hits_node, solution_layout


class SolutionLayoutTests(unittest.TestCase):
    def test_node_intersection_includes_boundary_contacts(self) -> None:
        for start, end, expected in [
            ((-100, 0), (100, 0), True),
            ((70, -100), (70, 100), True),
            ((-100, 78), (-70, 78), True),
            ((-1, 0), (1, 0), True),
            ((71, -100), (71, 100), False),
            ((-100, 79), (100, 79), False),
            ((-100, 77), (-71, 77), False),
        ]:
            with self.subTest(start=start, end=end):
                self.assertEqual(_hits_node(start, end, (0, 0)), expected)

    def setUp(self) -> None:
        self.nodes = ["A", "B", "C", "D", "E", "isolated"]
        self.edges = [("A", "C"), ("A", "D"), ("A", "E"),
                      ("B", "C"), ("B", "D"), ("B", "E")]
        self.links = [
            {"source": source, "target": target, "type": "uses", "references": [{"requires": []}]}
            for source, target in self.edges
        ]

    def test_is_deterministic_for_node_and_link_order(self) -> None:
        expected = solution_layout(self.nodes, self.links, [])
        self.assertEqual(expected, solution_layout(self.nodes[::-1], self.links[::-1], []))

    def test_planar_layout_avoids_crossings_and_keeps_isolated_nodes_nearby(self) -> None:
        layout = solution_layout(self.nodes, self.links, [])
        points = {node: (pos["x"], pos["y"]) for node, pos in layout.items()}

        def cross(a: tuple[float, float], b: tuple[float, float],
                  c: tuple[float, float]) -> float:
            return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

        for i, (source, target) in enumerate(self.edges):
            a, b = points[source], points[target]
            for other_source, other_target in self.edges[:i]:
                if {source, target} & {other_source, other_target}:
                    continue
                c, d = points[other_source], points[other_target]
                self.assertFalse(cross(a, b, c) * cross(a, b, d) < 0
                                 and cross(c, d, a) * cross(c, d, b) < 0)
            for node, point in points.items():
                if node in (source, target):
                    continue
                length_squared = math.dist(a, b) ** 2
                t = max(0, min(1, ((point[0] - a[0]) * (b[0] - a[0])
                                    + (point[1] - a[1]) * (b[1] - a[1])) / length_squared))
                closest = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
                self.assertGreaterEqual(math.dist(point, closest), math.hypot(70, 78))

        for index, first in enumerate(self.nodes):
            for second in self.nodes[:index]:
                self.assertGreaterEqual(math.dist(points[first], points[second]), 239)
        self.assertLessEqual(min(math.dist(points["isolated"], points[node])
                                 for node in self.nodes if node != "isolated"), 340)

    def test_inactive_options_do_not_affect_initial_layout(self) -> None:
        links = self.links + [{
            "source": "C", "target": "E", "type": "uses",
            "references": [{"requires": ["unselected"]}],
        }]
        groups = [{"proposals": ["selected", "unselected"]}]
        self.assertEqual(solution_layout(self.nodes, links, groups),
                         solution_layout(self.nodes, self.links, []))

    def test_empty_and_disconnected_graphs(self) -> None:
        self.assertEqual(solution_layout([], [], []), {})
        layout = solution_layout(["A", "B", "C"], [], [])
        self.assertEqual(set(layout), {"A", "B", "C"})
        self.assertLessEqual(
            max(math.dist((a["x"], a["y"]), (b["x"], b["y"]))
                for a in layout.values() for b in layout.values()),
            340,
        )


if __name__ == "__main__":
    unittest.main()
