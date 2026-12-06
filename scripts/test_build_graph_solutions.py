import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from build_graph_solutions import build_solution_graph, main


class SolutionGraphTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.solutions_dir = self.root / "pages" / "solutions"
        self.assets_dir = self.root / "site" / "assets"
        self.solutions_dir.mkdir(parents=True)
        self.assets_dir.mkdir(parents=True)
        (self.assets_dir / "core_it.svg").write_text("<svg/>", encoding="utf-8")
        (self.assets_dir / "econ_economics.svg").write_text("<svg/>", encoding="utf-8")

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def write_solution_sets(self, core_it_details: str, economics_details: str) -> None:
        (self.solutions_dir / "Core Tech.md").write_text(
            f"""# Core Tech

## Solutions for problems in Core IT Systems
- Description: Shared technology
- Proposals:
  - [[{{grid platform}}]]

### {{grid platform}}
- Overview: Grid services
- Details:
{core_it_details}
- Addresses:
  - [[A problem]]
- Fitness:
  - Directness: High
""",
            encoding="utf-8",
        )
        (self.solutions_dir / "Economic Systems.md").write_text(
            f"""# Economic Systems

## Solutions for problems in Economic Systems
- Description: Economic services
- Proposals:
  - [[{{currency platform}}]]

### {{currency platform}}
- Overview: Currency services
- Details:
{economics_details}
- Addresses:
  - [[A problem]]
- Fitness:
  - Directness: High
""",
            encoding="utf-8",
        )

    def test_builds_sets_proposals_and_typed_cross_set_links(self) -> None:
        self.write_solution_sets(
            """  - Uses [[Solutions for problems in Economic Systems]].
  - Is informed by [[Solutions for problems in Economic Systems]].
""",
            """  - Uses [[Solutions for problems in Core IT Systems]].
""",
        )

        graph = build_solution_graph(
            self.solutions_dir,
            self.assets_dir,
            {"A problem"},
        )

        self.assertEqual(
            [(item["id"], item["title"]) for item in graph["solutionSets"]],
            [
                ("Solutions for problems in Core IT Systems", "Core Tech"),
                ("Solutions for problems in Economic Systems", "Economic Systems"),
            ],
        )
        self.assertEqual(len(graph["proposals"]), 2)
        self.assertEqual(
            {proposal["id"]: proposal["addresses"] for proposal in graph["proposals"]},
            {
                "{currency platform}": ["A problem"],
                "{grid platform}": ["A problem"],
            },
        )
        self.assertEqual(
            {
                (link["source"], link["target"], link["type"])
                for link in graph["links"]
            },
            {
                ("Solutions for problems in Core IT Systems", "Solutions for problems in Economic Systems", "uses"),
                ("Solutions for problems in Core IT Systems", "Solutions for problems in Economic Systems", "is_informed_by"),
                ("Solutions for problems in Economic Systems", "Solutions for problems in Core IT Systems", "uses"),
            },
        )
        self.assertEqual(
            {link["type"] for link in graph["links"]},
            {"uses", "is_informed_by"},
        )

    def test_extracts_continued_addresses_and_validates_every_problem(self) -> None:
        self.write_solution_sets("", "")
        path = self.solutions_dir / "Core Tech.md"
        content = path.read_text(encoding="utf-8").replace(
            "- Addresses:\n  - [[A problem]]",
            "- Addresses:\n  - [[A problem]]\n    [[A second problem]]",
        )
        path.write_text(content, encoding="utf-8")

        graph = build_solution_graph(
            self.solutions_dir,
            self.assets_dir,
            {"A problem", "A second problem"},
        )

        grid = next(item for item in graph["proposals"] if item["id"] == "{grid platform}")
        self.assertEqual(grid["addresses"], ["A problem", "A second problem"])

    def test_same_set_proposal_references_do_not_create_graph_edges(self) -> None:
        self.write_solution_sets(
            """  - Uses [[{grid platform}]].
""",
            "",
        )

        graph = build_solution_graph(
            self.solutions_dir,
            self.assets_dir,
            {"A problem"},
        )

        self.assertEqual(graph["links"], [])

    def test_unknown_problem_reference_fails(self) -> None:
        self.write_solution_sets("", "")
        path = self.solutions_dir / "Core Tech.md"
        content = path.read_text(encoding="utf-8").replace(
            "[[A problem]]", "[[Missing problem]]"
        )
        path.write_text(content, encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "Unknown problems addressed"):
            build_solution_graph(self.solutions_dir, self.assets_dir, {"A problem"})

    def test_unknown_typed_solution_reference_fails(self) -> None:
        self.write_solution_sets(
            """  - Uses [[Missing proposal]].
""",
            "",
        )

        with self.assertRaisesRegex(ValueError, "Unknown solution reference"):
            build_solution_graph(
                self.solutions_dir,
                self.assets_dir,
                {"A problem"},
            )

    def test_main_loads_problem_graph_and_writes_solution_graph(self) -> None:
        self.write_solution_sets("", "")
        problem_graph = self.root / "problem_graph.json"
        problem_graph.write_text(
            json.dumps({"nodes": [{"id": "A problem"}]}),
            encoding="utf-8",
        )
        output = self.root / "output.json"
        with patch(
            "sys.argv",
            [
                "build_graph_solutions.py",
                "--solutions-dir", str(self.solutions_dir),
                "--assets-dir", str(self.assets_dir),
                "--problem-graph", str(problem_graph),
                "--out", str(output),
            ],
        ):
            self.assertEqual(main(), 0)

        graph = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(len(graph["solutionSets"]), 2)
        self.assertEqual(len(graph["proposals"]), 2)


if __name__ == "__main__":
    unittest.main()
