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
  - Is informed by [[Missing proposal]].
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
                ("Solutions for problems in Core IT Systems", "Core IT Systems"),
                ("Solutions for problems in Economic Systems", "Economic Systems"),
            ],
        )
        self.assertEqual(len(graph["proposals"]), 2)
        self.assertEqual(
            graph["solutionSets"][0]["content"],
            "- Description: Shared technology\n- Proposals:\n\t- [[{grid platform}]]",
        )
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
                ("Solutions for problems in Economic Systems", "Solutions for problems in Core IT Systems", "uses"),
            },
        )
        self.assertIn("Is informed by [[Missing proposal]]", next(
            proposal["content"] for proposal in graph["proposals"] if proposal["id"] == "{grid platform}"
        ))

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

    def test_option_groups_and_conditional_link_contributions(self) -> None:
        self.write_solution_sets(
            "  - Uses [[Solutions for problems in Economic Systems]].\n",
            "  - Uses [[{grid platform}]].\n"
            "  - Uses [[{alternative}]].\n"
            "  - Uses [[{grid platform}]] and [[{alternative}]].\n",
        )
        path = self.solutions_dir / "Core Tech.md"
        content = path.read_text(encoding="utf-8").replace(
            "### {grid platform}\n", "### {grid platform}\n- OPTIONGROUP: 1\n"
        )
        path.write_text(content + "\n### {alternative}\n- OPTIONGROUP: 1\n- Addresses:\n  - [[A problem]]\n", encoding="utf-8")
        graph = build_solution_graph(self.solutions_dir, self.assets_dir, {"A problem"})
        self.assertEqual(graph["optionGroups"], [{
            "id": "1", "solutionSetId": "Solutions for problems in Core IT Systems",
            "proposals": ["{grid platform}", "{alternative}"],
        }])
        self.assertIn("[[{grid platform}]] (selected), or", graph["solutionSets"][0]["content"])
        self.assertNotIn("OPTIONGROUP", next(p["content"] for p in graph["proposals"] if p["id"] == "{grid platform}"))
        links = {(link["source"], link["target"]): link for link in graph["links"]}
        self.assertEqual(
            links[("Solutions for problems in Core IT Systems", "Solutions for problems in Economic Systems")]["references"],
            [{"proposal": "{grid platform}", "requires": ["{grid platform}"]}],
        )
        self.assertEqual(
            links[("Solutions for problems in Economic Systems", "Solutions for problems in Core IT Systems")]["references"],
            [
                {"proposal": "{currency platform}", "requires": ["{alternative}"]},
                {"proposal": "{currency platform}", "requires": ["{alternative}", "{grid platform}"]},
                {"proposal": "{currency platform}", "requires": ["{grid platform}"]},
            ],
        )

    def test_option_group_cannot_span_solution_sets(self) -> None:
        self.write_solution_sets("", "")
        for path in self.solutions_dir.glob("*.md"):
            content = path.read_text(encoding="utf-8")
            path.write_text(content.replace("- Overview:", "- OPTIONGROUP: shared\n- Overview:"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "OPTIONGROUP shared belongs to multiple"):
            build_solution_graph(self.solutions_dir, self.assets_dir, {"A problem"})

    def test_nested_relations_inherit_option_conditions_from_parent_lines(self) -> None:
        self.write_solution_sets(
            "",
            "  - Conditional on [[{grid platform}]]:\n"
            "    - Uses [[Solutions for problems in Core IT Systems]].\n",
        )
        path = self.solutions_dir / "Core Tech.md"
        content = path.read_text(encoding="utf-8").replace(
            "### {grid platform}\n", "### {grid platform}\n- OPTIONGROUP: 1\n"
        )
        path.write_text(content, encoding="utf-8")
        graph = build_solution_graph(self.solutions_dir, self.assets_dir, {"A problem"})
        self.assertEqual(graph["links"][0]["references"], [
            {"proposal": "{currency platform}", "requires": ["{grid platform}"]}
        ])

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
