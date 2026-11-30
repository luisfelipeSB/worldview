import argparse
import colorsys
import json
import re
import sys
from collections import deque
from pathlib import Path
from typing import Any


LINK_RE = re.compile(r"\[\[([^\[\]]+?)\]\]")
BULLET_RE = re.compile(r"^([ \t]*)[-*+]\s+(.*?)\s*$")
TOPIC_MARKER = "<!-- worldview:topic -->"
TOPIC_HEADING_RE = re.compile(r"^ {0,3}##\s+(.+?)\s*$")
TOPIC_TYPE_RE = re.compile(r"^- Type:\s*(.*?)\s*$", re.IGNORECASE)
NODE_TYPES = {"problem", "solution", "component"}
COLOR_PALETTE = [
    "#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd",
    "#8c564b", "#e377c2", "#7f7f7f", "#bcbd22", "#17becf",
]
SOLUTION_COLORS = {
    "#FF6B6B": "Red",
    "#4ECDC4": "Teal",
    "#45B7D1": "Blue",
    "#96CEB4": "Green",
    "#FFEAA7": "Yellow",
    "#DDA15E": "Brown",
    "#BC6C25": "Dark Brown",
    "#D4A5A5": "Mauve",
    "#9B59B6": "Purple",
    "#E74C3C": "Crimson",
}


def _iter_markdown_files(notes_dir: Path) -> list[Path]:
    excluded = {".git", ".github", "site", "scripts"}
    return sorted(
        path for path in notes_dir.rglob("*.md")
        if not any(
            part.startswith(".") or part in excluded
            for part in path.relative_to(notes_dir).parts
        )
    )


def _is_topic_markdown(markdown: str) -> bool:
    return markdown.lstrip().startswith(TOPIC_MARKER)


def _parse_topic_markdown(markdown: str, source: Path) -> list[dict[str, str]]:
    if not _is_topic_markdown(markdown):
        raise ValueError(f"Not a topic Markdown file: {source}")

    lines = markdown.splitlines()
    headings: list[tuple[int, str]] = []
    fence_char = None
    fence_length = 0

    for index, line in enumerate(lines):
        if fence_char:
            closing = re.match(r"^\s*(`+|~+)\s*$", line)
            if (
                closing
                and closing.group(1)[0] == fence_char
                and len(closing.group(1)) >= fence_length
            ):
                fence_char = None
            continue

        opening = re.match(r"^\s*(`{3,}|~{3,})", line)
        if opening:
            fence_char = opening.group(1)[0]
            fence_length = len(opening.group(1))
            continue

        heading = TOPIC_HEADING_RE.match(line)
        if heading:
            title = heading.group(1).strip()
            if not title:
                raise ValueError(f"Empty record title in {source}")
            headings.append((index, title))

    if not headings:
        raise ValueError(f"No node records found in {source}")

    records = []
    for position, (start, title) in enumerate(headings):
        end = headings[position + 1][0] if position + 1 < len(headings) else len(lines)
        record_type = None
        content = []

        for line in lines[start + 1:end]:
            type_field = TOPIC_TYPE_RE.fullmatch(line)
            if not type_field:
                content.append(line)
                continue
            if record_type is not None:
                raise ValueError(f"Duplicate Type field in {source}: {title}")
            record_type = type_field.group(1).lower()
            if record_type not in NODE_TYPES:
                raise ValueError(f"Invalid Type field in {source}: {title}")

        if record_type is None:
            raise ValueError(f"Missing Type field in {source}: {title}")
        records.append({
            "id": title,
            "type": record_type,
            "content": "\n".join(content).strip(),
        })

    record_ids = [record["id"] for record in records]
    if len(record_ids) != len(set(record_ids)):
        raise ValueError(f"Duplicate record title in {source}")
    return records


def _parse_entities_md(markdown: str) -> tuple[list[dict[str, Any]], dict[str, str | None]]:
    tree: list[dict[str, Any]] = []
    parent_by_name: dict[str, str | None] = {}
    stack: list[tuple[int, dict[str, Any]]] = []

    for line in markdown.splitlines():
        bullet = BULLET_RE.match(line)
        if not bullet:
            continue

        name = bullet.group(2).strip()
        if not name:
            continue
        if name in parent_by_name:
            raise ValueError(f"Duplicate entity: {name}")

        indent = len(bullet.group(1).expandtabs())
        node = {"name": name, "children": []}
        while stack and indent <= stack[-1][0]:
            stack.pop()

        if stack:
            stack[-1][1]["children"].append(node)
            parent_by_name[name] = stack[-1][1]["name"]
        else:
            tree.append(node)
            parent_by_name[name] = None
        stack.append((indent, node))

    return tree, parent_by_name


def _expand_entities_with_ancestors(
    entities: set[str], parent_by_name: dict[str, str | None]
) -> set[str]:
    expanded = set(entities)
    for entity in entities:
        while parent := parent_by_name.get(entity):
            expanded.add(parent)
            entity = parent
    return expanded


def _section_bullets(markdown: str, section_name: str) -> list[tuple[int, str]]:
    lines = markdown.splitlines()
    for index, line in enumerate(lines):
        section = BULLET_RE.match(line)
        if not section or not section.group(2).strip().startswith(section_name):
            continue

        base_indent = len(section.group(1).expandtabs())
        items = []
        for child in lines[index + 1:]:
            if not child.strip():
                continue
            bullet = BULLET_RE.match(child)
            indent = (
                len(bullet.group(1).expandtabs())
                if bullet
                else len(child) - len(child.lstrip())
            )
            if indent <= base_indent:
                break
            if bullet:
                items.append((indent, bullet.group(2).strip()))
        return items
    return []


def _extract_affected_entities(markdown: str) -> list[str]:
    items = _section_bullets(markdown, "Affected entities:")
    if not items:
        return []

    direct_indent = items[0][0]
    return [
        cleaned
        for indent, item in items
        if indent == direct_indent
        and (cleaned := re.sub(r"\s*\([^)]*\)\s*$", "", item).strip())
    ]


def _extract_links(markdown: str) -> list[str]:
    return [
        target.strip().removesuffix(".md")
        for match in LINK_RE.finditer(markdown)
        if (target := match.group(1).strip())
    ]


def _extract_section_links(markdown: str, section_name: str) -> list[str]:
    return [
        link
        for _, item in _section_bullets(markdown, section_name)
        for link in _extract_links(item)
    ]


def _ancestor_paths(root_ids: list[str], node_ids: list[str], outbound: dict[str, list[str]]) -> dict[str, list[str]]:
    parents: dict[str, str | None] = dict.fromkeys(root_ids)
    queue = deque(parents)

    while queue:
        parent = queue.popleft()
        for child in outbound.get(parent, []):
            if child not in parents:
                parents[child] = parent
                queue.append(child)

    paths = {}
    for node_id in node_ids:
        if node_id not in parents:
            paths[node_id] = [node_id]
            continue
        path = []
        current = node_id
        while current is not None:
            path.append(current)
            current = parents[current]
        paths[node_id] = path[::-1]
    return paths


def _lighten_color(hex_color: str, amount: float) -> str:
    color = hex_color.lstrip("#")
    rgb = tuple(int(color[index:index + 2], 16) / 255 for index in (0, 2, 4))
    hue, lightness, saturation = colorsys.rgb_to_hls(*rgb)
    lightness = max(0.2, min(0.95, lightness + amount))
    red, green, blue = colorsys.hls_to_rgb(hue, lightness, saturation)
    return f"#{int(red * 255):02x}{int(green * 255):02x}{int(blue * 255):02x}"


def _compute_colors(graph: dict[str, Any]) -> None:
    nodes = graph["nodes"]
    roots = graph["roots"]
    root_ids = set(roots)
    colors = {}
    for index, root in enumerate(roots):
        colors[root] = COLOR_PALETTE[index % len(COLOR_PALETTE)]

    subtree_roots: dict[str, set[str]] = {}
    for node in nodes:
        path = node["ancestorPath"]
        if len(path) > 1 and path[1] != node["id"] and path[1] not in root_ids:
            subtree_roots.setdefault(path[0], set()).add(path[1])

    for root, children in subtree_roots.items():
        base_color = colors.get(root, "#666666")
        for index, child in enumerate(sorted(children)):
            shade = ((index % 3) - 1) * 0.12
            colors[child] = _lighten_color(base_color, shade)

    for node in nodes:
        path = node["ancestorPath"]
        root = path[0] if path else None
        node["color"] = colors.get(
            path[1] if len(path) > 1 else node["id"],
            colors.get(root, "#888888"),
        )
        node["rootColor"] = colors.get(root, "#888888") if root in root_ids else "#888888"


def build_graph(
    notes_dir: Path,
    root_ids: list[str],
    exclude_ids: set[str],
    entities_path: Path,
) -> dict[str, Any]:
    if not entities_path.exists():
        raise ValueError(f"Entities file not found: {entities_path}")

    entity_tree, entity_parents = _parse_entities_md(
        entities_path.read_text(encoding="utf-8", errors="replace")
    )
    entity_names = set(entity_parents)
    nodes_by_id: dict[str, dict[str, Any]] = {}
    solutions: dict[str, dict[str, str]] = {}
    components: dict[str, dict[str, str]] = {}
    seen_ids = set()

    for file_path in _iter_markdown_files(notes_dir):
        source = file_path.read_text(encoding="utf-8", errors="replace")
        if _is_topic_markdown(source):
            records = _parse_topic_markdown(source, file_path)
        else:
            note_id = file_path.stem
            if note_id in exclude_ids:
                continue
            record_type = (
                "solution" if note_id.startswith("Solution - ")
                else "component" if note_id.startswith("{") and note_id.endswith("}")
                else "problem"
            )
            records = [{"id": note_id, "type": record_type, "content": source}]

        for record in records:
            note_id = record["id"]
            if note_id in exclude_ids:
                continue
            if note_id in seen_ids:
                raise ValueError(f"Duplicate note id: {note_id}")
            seen_ids.add(note_id)

            content = record["content"]
            if record["type"] == "solution":
                solutions[note_id] = {"id": note_id, "content": content}
            elif record["type"] == "component":
                components[note_id] = {"id": note_id, "content": content}
            else:
                content = content.strip()
                if not content:
                    raise ValueError(f"Empty note: {note_id}")
                affected = _extract_affected_entities(content)
                invalid = [name for name in affected if name not in entity_names]
                if invalid:
                    raise ValueError(f"Invalid entities in {note_id}: {', '.join(invalid)}")
                nodes_by_id[note_id] = {
                    "id": note_id,
                    "title": note_id,
                    "content": content,
                    "affectedEntities": sorted(
                        _expand_entities_with_ancestors(set(affected), entity_parents),
                        key=str.lower,
                    ),
                }

    all_ids = set(nodes_by_id) | set(solutions) | set(components)
    missing_roots = [root for root in root_ids if root not in all_ids]
    if missing_roots:
        raise ValueError(f"Root ids not found: {', '.join(missing_roots)}")

    node_ids = sorted(nodes_by_id, key=lambda note_id: f"{note_id}.md")
    inbound = {node_id: [] for node_id in node_ids}
    outbound = {node_id: [] for node_id in node_ids}
    links = []
    missing_links: dict[str, set[str]] = {}

    for source_id in node_ids:
        for target in _extract_links(nodes_by_id[source_id]["content"]):
            if target not in all_ids:
                missing_links.setdefault(source_id, set()).add(target)
            elif target in nodes_by_id:
                links.append({"source": source_id, "target": target})
                outbound[source_id].append(target)
                inbound[target].append(source_id)

    for source_id, record in (*solutions.items(), *components.items()):
        for target in _extract_links(record["content"]):
            if target not in all_ids:
                missing_links.setdefault(source_id, set()).add(target)

    if missing_links:
        details = [
            f"- {source} -> [[{target}]]"
            for source, targets in sorted(missing_links.items())
            for target in sorted(targets)
        ]
        raise ValueError("Missing linked notes:\n" + "\n".join(details))

    solution_metadata = {
        solution_id: {
            "addresses": _extract_section_links(solution["content"], "Addresses"),
            "components": _extract_section_links(solution["content"], "Components"),
        }
        for solution_id, solution in solutions.items()
    }
    component_links = {
        component_id: _extract_links(component["content"])
        for component_id, component in components.items()
    }
    ancestor_paths = _ancestor_paths(root_ids, node_ids, outbound)
    solution_color_list = list(SOLUTION_COLORS)
    solution_colors = {
        solution_id: solution_color_list[index % len(solution_color_list)]
        for index, solution_id in enumerate(sorted(solutions))
    }

    nodes = []
    for record in sorted(nodes_by_id.values(), key=lambda item: item["id"].lower()):
        node_id = record["id"]
        addressing = [
            solution_id for solution_id, metadata in solution_metadata.items()
            if node_id in metadata["addresses"]
        ]
        parents = inbound[node_id]
        node = {
            "id": node_id,
            "title": node_id,
            "content": record["content"],
            "affectedEntities": record["affectedEntities"],
            "ancestorPath": ancestor_paths[node_id],
            "addressingSolutionIds": addressing,
            "addressedByHtml": (
                "<ul><li>Addressed by:<ul>"
                + "".join(f"<li>[[{solution_id}]]</li>" for solution_id in addressing)
                + "</ul></li></ul>"
                if addressing else ""
            ),
            "parentReferencesHtml": (
                "<ul><li>Influenced by:<ul>"
                + "".join(f"<li>[[{parent_id}]]</li>" for parent_id in parents)
                + "</ul></li></ul>"
                if parents else ""
            ),
        }
        nodes.append(node)

    readme = next((node for node in nodes if node["id"] == "README"), None)
    if readme:
        readme["content"] += "\n<br><br>\n---\n<br>\n"
        by_address_count = sorted(
            solutions,
            key=lambda solution_id: len(solution_metadata[solution_id]["addresses"]),
            reverse=True,
        )
        index_rows = "\n".join(f"| [[{solution_id}]] |" for solution_id in by_address_count)
        readme["content"] += f"\n\n| <h3>Solutions index</h3> |\n|---|\n{index_rows}"

    inbound = {
        node_id: sorted(set(parents), key=str.lower)
        for node_id, parents in inbound.items()
    }
    outbound = {
        node_id: sorted(set(children), key=str.lower)
        for node_id, children in outbound.items()
    }
    graph = {
        "nodes": nodes,
        "links": links,
        "roots": root_ids,
        "inbound": inbound,
        "outbound": outbound,
        "entityTree": entity_tree,
        "solutions": [
            {
                "id": solution_id,
                "title": solution_id,
                "content": solutions[solution_id]["content"],
                "color": solution_colors[solution_id],
                "components": solution_metadata[solution_id]["components"],
                "addresses": solution_metadata[solution_id]["addresses"],
            }
            for solution_id in sorted(solutions)
        ],
        "components": [
            {
                "id": component_id,
                "title": component_id,
                "content": components[component_id]["content"],
                "links": component_links[component_id],
            }
            for component_id in sorted(components)
        ],
    }
    _compute_colors(graph)
    return graph


def main() -> int:
    project_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Build the Worldview problem graph")
    parser.add_argument("--notes-dir", default=project_root / "pages")
    parser.add_argument("--roots", default=project_root / "pages" / "contents.md")
    parser.add_argument("--exclude", default=project_root / "site" / "exclude.json")
    parser.add_argument("--entities", default=project_root / "pages" / "Entities.md")
    parser.add_argument("--out", default=project_root / "site" / "data" / "graph.json")
    args = parser.parse_args()

    roots_path = Path(args.roots)
    root_ids = _extract_links(roots_path.read_text(encoding="utf-8", errors="replace"))

    exclude_path = Path(args.exclude)
    exclude_ids = (
        set(json.loads(exclude_path.read_text(encoding="utf-8", errors="replace")))
        if exclude_path.exists()
        else set()
    )
    graph = build_graph(
        Path(args.notes_dir),
        root_ids,
        exclude_ids,
        Path(args.entities),
    )

    output_path = Path(args.out)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(graph, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
