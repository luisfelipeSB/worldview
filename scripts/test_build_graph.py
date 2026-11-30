import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from build_graph import _parse_topic_markdown, build_graph, main


class TopicMarkdownTests(unittest.TestCase):
    def test_build_graph_reads_multiple_typed_records_and_keeps_cycles(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            notes_dir = root / "pages"
            notes_dir.mkdir()
            topic_path = notes_dir / "Pilot.md"
            topic_path.write_text(
                """<!-- worldview:topic -->
# Pilot

## Root
- Type: problem
- Influences:
  - [[Child]]

## Child
- Type: problem
- Affected entities:
  - The Judiciary
- Influences:
  - [[Root]]

## Solution - Pilot
- Type: solution
- Addresses:
  - [[Child]]
- Components:
  - [[{pilot component}]]

## {pilot component}
- Type: component
- Uses:
  - [[Child]]

## README
- Type: problem
- Introduction
""",
                encoding="utf-8",
            )
            entities_path = root / "Entities.md"
            entities_path.write_text(
                "- Governance Entities\n"
                "  - Governance Bodies\n"
                "    - The Judiciary\n",
                encoding="utf-8",
            )

            graph = build_graph(notes_dir, ["Root"], entities_path)

        node_by_id = {node["id"]: node for node in graph["nodes"]}
        self.assertEqual(graph["outbound"]["Root"], ["Child"])
        self.assertEqual(graph["outbound"]["Child"], ["Root"])
        self.assertEqual(node_by_id["Child"]["ancestorPath"], ["Root", "Child"])
        self.assertEqual(
            node_by_id["Child"]["affectedEntities"],
            ["Governance Bodies", "Governance Entities", "The Judiciary"],
        )
        self.assertNotIn("- Type: problem", node_by_id["Child"]["content"])
        self.assertNotIn("domains", node_by_id["Child"])
        self.assertEqual(graph["solutions"][0]["addresses"], ["Child"])
        self.assertEqual(graph["solutions"][0]["components"], ["{pilot component}"])
        self.assertEqual(graph["components"][0]["links"], ["Child"])
        self.assertTrue(node_by_id["Child"]["color"])
        self.assertTrue(node_by_id["Child"]["rootColor"])

    def test_invalid_topic_record_type_fails(self) -> None:
        markdown = (
            "<!-- worldview:topic -->\n"
            "# Pilot\n"
            "## A problem\n"
            "- Type: domain\n"
            "- Body\n"
        )
        with self.assertRaisesRegex(ValueError, "Invalid Type field"):
            _parse_topic_markdown(markdown, Path("Pilot.md"))

    def test_shared_node_uses_first_root_in_configured_order(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            notes_dir = root / "pages"
            notes_dir.mkdir()
            (notes_dir / "Pilot.md").write_text(
                """<!-- worldview:topic -->
## First
- Type: problem
- Influences:
  - [[Shared]]

## Second
- Type: problem
- Influences:
  - [[Shared]]

## Shared
- Type: problem
- Description
""",
                encoding="utf-8",
            )
            entities_path = root / "Entities.md"
            entities_path.write_text("- Public\n", encoding="utf-8")

            graph = build_graph(notes_dir, ["Second", "First"], entities_path)

        node = next(node for node in graph["nodes"] if node["id"] == "Shared")
        self.assertEqual(node["ancestorPath"], ["Second", "Shared"])

    def test_quoted_problem_title_resolves_as_a_direct_link(self) -> None:
        title = 'High rate of "overweightness" and obesity'
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            notes_dir = root / "pages"
            notes_dir.mkdir()
            (notes_dir / "Pilot.md").write_text(
                f"""<!-- worldview:topic -->
## Root
- Type: problem
- Influences:
  - [[{title}]]

## {title}
- Type: problem
- Description
""",
                encoding="utf-8",
            )
            entities_path = root / "Entities.md"
            entities_path.write_text("- Public\n", encoding="utf-8")

            graph = build_graph(notes_dir, ["Root"], entities_path)

        self.assertEqual(graph["outbound"]["Root"], [title])

    def test_build_does_not_rewrite_legacy_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            notes_dir = root / "pages"
            notes_dir.mkdir()
            note_path = notes_dir / "Root.md"
            note_path.write_text("Text without a leading bullet.\n", encoding="utf-8")
            roots_path = notes_dir / "contents.md"
            roots_path.write_text("[[Root]]", encoding="utf-8")
            entities_path = notes_dir / "Entities.md"
            entities_path.write_text("- Public\n", encoding="utf-8")
            output_path = root / "graph.json"
            with patch(
                "sys.argv",
                [
                    "build_graph.py",
                    "--notes-dir", str(notes_dir),
                    "--roots", str(roots_path),
                    "--entities", str(entities_path),
                    "--out", str(output_path),
                ],
            ):
                self.assertEqual(main(), 0)
            self.assertEqual(note_path.read_text(encoding="utf-8"), "Text without a leading bullet.\n")
            graph = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual([node["id"] for node in graph["nodes"]], ["Root"])


if __name__ == "__main__":
    unittest.main()
