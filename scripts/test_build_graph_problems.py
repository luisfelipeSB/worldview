import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from build_graph_problems import _extract_section_links, _parse_topic_markdown, _section_bullets, build_graph_problems, main


class TopicMarkdownTests(unittest.TestCase):
    def test_section_parsing_keeps_inline_links_and_indented_lines(self) -> None:
        markdown = ("- Details: [[Inline]]\n\t- First [[One]]\n"
                    "\t  continuation [[Two]]\n\n\t\t- Nested [[Three]]\n"
                    "- Other: [[Outside]]\n")
        self.assertEqual(_extract_section_links(markdown, "Details:"),
                         ["Inline", "One", "Two", "Three"])
        self.assertEqual(_section_bullets(markdown, "Details:"),
                         [(8, "First [[One]]"), (16, "Nested [[Three]]")])
        self.assertEqual(_extract_section_links(markdown, "Missing:"), [])

    def test_section_parsing_accepts_plain_headers_with_blank_lines(self) -> None:
        markdown = "Details:\n- Uses [[A]].\n  - Nested [[B]]\nAddresses:\n- [[C]]\n\nFitness:\n- [[D]]\n"
        self.assertEqual(_extract_section_links(markdown, "Details:"), ["A", "B"])
        self.assertEqual(_extract_section_links(markdown, "Addresses"), ["C"])

    def test_build_graph_infers_record_types_and_keeps_cycles(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            notes_dir = root / "pages"
            problems_dir = notes_dir / "problems"
            solutions_dir = notes_dir / "solutions"
            problems_dir.mkdir(parents=True)
            solutions_dir.mkdir()
            (problems_dir / "Pilot.md").write_text(
                """# Pilot

## Root
- Influences:
  - [[Child]]

## Child
- Affected entities:
  - The Judiciary
- Influences:
  - [[Root]]

""",
                encoding="utf-8",
            )
            (solutions_dir / "Pilot.md").write_text(
                """# Pilot solutions

## Pilot
- Description: Pilot

### {pilot component}
- Addresses:
  - [[Child]]
    [[Root]]
- Uses:
  - [[Child]]
""",
                encoding="utf-8",
            )
            entities_path = root / "entities.md"
            entities_path.write_text(
                "- Governance Entities\n"
                "  - Governance Bodies\n"
                "    - The Judiciary\n",
                encoding="utf-8",
            )

            graph = build_graph_problems(notes_dir, ["Root"], entities_path)

        node_by_id = {node["id"]: node for node in graph["nodes"]}
        self.assertEqual(graph["outbound"]["Root"], ["Child"])
        self.assertEqual(graph["outbound"]["Child"], ["Root"])
        self.assertEqual(node_by_id["Child"]["ancestorPath"], ["Root", "Child"])
        self.assertEqual(
            node_by_id["Child"]["affectedEntities"],
            ["Governance Bodies", "Governance Entities", "The Judiciary"],
        )
        self.assertEqual(graph["systems"][0]["addresses"], ["Child", "Root"])
        self.assertEqual(graph["systems"][0]["components"], ["{pilot component}"])
        self.assertEqual(
            graph["systems"][0]["content"],
            "- Description: Pilot\n\nProposals:\n\n- Establish [[{pilot component}]]",
        )
        self.assertEqual(node_by_id["Child"]["addressingSystemIds"], ["Pilot"])
        self.assertEqual(graph["components"][0]["links"], ["Child", "Root", "Child"])
        self.assertTrue(node_by_id["Child"]["color"])
        self.assertTrue(node_by_id["Child"]["rootColor"])

    def test_solution_parser_generates_proposals_for_each_system(self) -> None:
        markdown = """## First system
- Description: First
### {first}
### {second}
## Empty system
## Second system
### {third}
"""
        records = _parse_topic_markdown(markdown, Path("solutions.md"), "solutions")
        self.assertEqual(
            records[0]["content"],
            "- Description: First\n\nProposals:\n\n- Establish [[{first}]]\n- Establish [[{second}]]",
        )
        self.assertEqual(records[3]["content"], "")
        self.assertEqual(records[4]["content"], "\nProposals:\n\n- Establish [[{third}]]")

    def test_option_groups_are_removed_from_problem_view_content(self) -> None:
        markdown = """## System
- Description: Options
### {first}
- OPTIONGROUP: 1
- Addresses:
  - [[First problem]]
### {ordinary}
- Overview: Ordinary
### {third}
- OPTIONGROUP: second
### {second}
- OPTIONGROUP: 1
- Addresses:
  - [[Second problem]]
### {fourth}
- OPTIONGROUP: second
"""
        records = _parse_topic_markdown(markdown, Path("solutions.md"), "solutions")
        self.assertNotIn("OPTIONGROUP", records[1]["content"])
        self.assertIn(
            "- Establish [[{first}]]\n- Establish [[{ordinary}]]\n- Establish [[{third}]]\n- Establish [[{second}]]\n- Establish [[{fourth}]]",
            records[0]["content"],
        )
        grouped = _parse_topic_markdown(markdown, Path("solutions.md"), "solutions", group_options=True)
        self.assertIn(
            "- Either,\n\t- [[{first}]] (selected), or\n\t- [[{second}]]\n- Establish [[{ordinary}]]",
            grouped[0]["content"],
        )
        self.assertIn("\t- [[{third}]] (selected), or\n\t- [[{fourth}]]", grouped[0]["content"])

    def test_option_group_attribute_must_be_nonempty_and_unique(self) -> None:
        for attributes in ("- OPTIONGROUP:\n", "- OPTIONGROUP: 1\n- OPTIONGROUP: 2\n"):
            with self.subTest(attributes=attributes), self.assertRaisesRegex(ValueError, "Invalid OPTIONGROUP"):
                _parse_topic_markdown(f"## System\n### Proposal\n{attributes}", Path("solutions.md"), "solutions")

    def test_problem_graph_rejects_option_groups_spanning_systems(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            notes = root / "pages"
            (notes / "solutions").mkdir(parents=True)
            (notes / "Root.md").write_text("Root", encoding="utf-8")
            (notes / "solutions" / "systems.md").write_text(
                "## First\n### One\n- OPTIONGROUP: 1\n## Second\n### Two\n- OPTIONGROUP: 1\n",
                encoding="utf-8",
            )
            entities = root / "entities.md"
            entities.write_text("- Public\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "OPTIONGROUP 1 belongs to multiple"):
                build_graph_problems(notes, ["Root"], entities)

    def test_problem_graph_keeps_problems_addressed_by_both_options(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            notes = root / "pages"
            (notes / "solutions").mkdir(parents=True)
            (notes / "Root.md").write_text("[[Second]]", encoding="utf-8")
            (notes / "Second.md").write_text("Second problem", encoding="utf-8")
            (notes / "solutions" / "systems.md").write_text(
                "## System\n### One\n- OPTIONGROUP: 1\n- Addresses:\n  - [[Root]]\n"
                "### Two\n- OPTIONGROUP: 1\n- Addresses:\n  - [[Second]]\n"
                "## Z system\n### Three & <test>\n- Addresses:\n  - [[Root]]\n## ZZ Empty system\n",
                encoding="utf-8",
            )
            entities = root / "entities.md"
            entities.write_text("- Public\n", encoding="utf-8")
            graph = build_graph_problems(notes, ["Root"], entities)
            (notes / "Solutions Index.md").write_text("Duplicate", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate note id: Solutions Index"):
                build_graph_problems(notes, ["Root"], entities)
        nodes = {node["id"]: node for node in graph["nodes"]}
        self.assertEqual(nodes["Root"]["addressingSystemIds"], ["System", "Z system"])
        self.assertEqual(nodes["Second"]["addressingSystemIds"], ["System"])
        self.assertEqual(graph["systems"][0]["addresses"], ["Root", "Second"])
        self.assertNotIn("(selected)", graph["systems"][0]["content"])
        self.assertTrue(all("OPTIONGROUP" not in item["content"] for item in graph["components"]))
        self.assertEqual(nodes["Solutions Index"]["content"],
                         "<h3>System</h3>\n<ul><li>Establish [[One]]</li><li>Establish [[Two]]</li></ul>\n"
                         "<h3>Z system</h3>\n<ul><li>Establish [[Three &amp; &lt;test&gt;]]</li></ul>\n<h3>ZZ Empty system</h3>\n<ul></ul>")
        self.assertEqual(graph["outbound"]["Solutions Index"], [])

    def test_topic_parser_rejects_component_without_parent_system(self) -> None:
        markdown = (
            "### {orphan component}\n"
            "- Body\n"
        )
        with self.assertRaisesRegex(ValueError, "no parent system"):
            _parse_topic_markdown(markdown, Path("pages/solutions/Pilot.md"), "solutions")

    def test_problem_topic_records_must_use_level_two_headings(self) -> None:
        markdown = (
            "### Not a problem record\n"
            "- Body\n"
        )
        with self.assertRaisesRegex(ValueError, "level-two headings"):
            _parse_topic_markdown(markdown, Path("pages/problems/Pilot.md"), "problems")

    def test_shared_node_uses_first_root_in_configured_order(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            notes_dir = root / "pages"
            notes_dir.mkdir()
            problems_dir = notes_dir / "problems"
            problems_dir.mkdir(parents=True)
            (problems_dir / "Pilot.md").write_text(
                """## First
- Influences:
  - [[Shared]]

## Second
- Influences:
  - [[Shared]]

## Shared
- Description
""",
                encoding="utf-8",
            )
            entities_path = root / "entities.md"
            entities_path.write_text("- Public\n", encoding="utf-8")

            graph = build_graph_problems(notes_dir, ["Second", "First"], entities_path)

        node = next(node for node in graph["nodes"] if node["id"] == "Shared")
        self.assertEqual(node["ancestorPath"], ["Second", "Shared"])

    def test_quoted_problem_title_resolves_as_a_direct_link(self) -> None:
        title = 'High rate of "overweightness" and obesity'
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            notes_dir = root / "pages"
            notes_dir.mkdir()
            problems_dir = notes_dir / "problems"
            problems_dir.mkdir(parents=True)
            (problems_dir / "Pilot.md").write_text(
                f"""## Root
- Influences:
  - [[{title}]]

## {title}
- Description
""",
                encoding="utf-8",
            )
            entities_path = root / "entities.md"
            entities_path.write_text("- Public\n", encoding="utf-8")

            graph = build_graph_problems(notes_dir, ["Root"], entities_path)

        self.assertEqual(graph["outbound"]["Root"], [title])

    def test_build_does_not_rewrite_legacy_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            notes_dir = root / "pages"
            notes_dir.mkdir()
            note_path = notes_dir / "Root.md"
            note_path.write_text("Text without a leading bullet.\n", encoding="utf-8")
            (notes_dir / "README.md").write_text("[[Missing]]", encoding="utf-8")
            roots_path = notes_dir / "contents.md"
            roots_path.write_text("[[Root]]", encoding="utf-8")
            entities_path = notes_dir / "entities.md"
            entities_path.write_text("- Public\n", encoding="utf-8")
            output_path = root / "graph.json"
            with patch(
                "sys.argv",
                [
                    "build_graph_problems.py",
                    "--notes-dir", str(notes_dir),
                    "--roots", str(roots_path),
                    "--entities", str(entities_path),
                    "--out", str(output_path),
                ],
            ):
                self.assertEqual(main(), 0)
            self.assertEqual(note_path.read_text(encoding="utf-8"), "Text without a leading bullet.\n")
            graph = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual([node["id"] for node in graph["nodes"]], ["Root", "Solutions Index"])


if __name__ == "__main__":
    unittest.main()
