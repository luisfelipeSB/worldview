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
TOPIC_HEADING_RE = re.compile(r"^ {0,3}(#{2,3})\s+(.+?)\s*$")
EXCLUDED_NOTE_FILES = {Path("contents.md"), Path("entities.md")}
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
        if path.relative_to(notes_dir) not in EXCLUDED_NOTE_FILES
        if not any(
            part.startswith(".") or part in excluded
            for part in path.relative_to(notes_dir).parts
        )
    )


def _parse_topic_markdown(
    markdown: str, source: Path, category: str, *, group_options: bool = False
) -> list[dict[str, str]]:
    if category not in {"problems", "solutions"}:
        raise ValueError(f"Topic file must be inside a problems or solutions folder: {source}")

    lines = markdown.splitlines()
    headings: list[tuple[int, int, str]] = []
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
            level = len(heading.group(1))
            title = heading.group(2).strip()
            if not title:
                raise ValueError(f"Empty record title in {source}")
            headings.append((index, level, title))

    if not headings:
        raise ValueError(f"No node records found in {source}")

    records = []
    has_solution_heading = False
    for position, (start, level, title) in enumerate(headings):
        end = headings[position + 1][0] if position + 1 < len(headings) else len(lines)
        if category == "problems":
            if level != 2:
                raise ValueError(f"Problem records must use level-two headings in {source}: {title}")
            record_type = "problem"
        elif level == 2:
            has_solution_heading = True
            record_type = "solution"
        elif has_solution_heading:
            record_type = "component"
        else:
            raise ValueError(f"Component has no parent solution in {source}: {title}")

        record = {
            "id": title,
            "type": record_type,
            "content": "\n".join(lines[start + 1:end]).strip(),
        }
        if record_type == "component":
            content_lines = record["content"].splitlines()
            option_group = None
            fence = None
            kept = []
            for line in content_lines:
                marker = re.match(r"^\s*(`{3,}|~{3,})", line)
                if marker:
                    token = marker.group(1)
                    if fence is None:
                        fence = token
                    elif token[0] == fence[0] and len(token) >= len(fence):
                        fence = None
                    kept.append(line)
                    continue
                attribute = re.match(r"^ {0,3}[-*+]\s+OPTIONGROUP\s*:\s*(.*?)\s*$", line)
                if fence is None and attribute:
                    if option_group is not None or not attribute.group(1):
                        raise ValueError(f"Invalid OPTIONGROUP in {title} ({source})")
                    option_group = attribute.group(1)
                else:
                    kept.append(line)
            if option_group is not None:
                record["optionGroup"] = option_group
                record["content"] = "\n".join(kept).strip()
        records.append(record)

    record_ids = [record["id"] for record in records]
    if len(record_ids) != len(set(record_ids)):
        raise ValueError(f"Duplicate record title in {source}")

    if category == "solutions":
        solution_proposals: list[tuple[dict[str, str], list[dict[str, str]]]] = []
        for record in records:
            if record["type"] == "solution":
                solution_proposals.append((record, []))
            else:
                solution_proposals[-1][1].append(record)
        for solution, proposals in solution_proposals:
            if proposals:
                groups: dict[str, list[str]] = {}
                if group_options:
                    for proposal in proposals:
                        if group := proposal.get("optionGroup"):
                            groups.setdefault(group, []).append(proposal["id"])
                listed_groups = set()
                lines = ["- Proposals:"]
                for proposal in proposals:
                    group = proposal.get("optionGroup") if group_options else None
                    if not group:
                        lines.append(f"\t- [[{proposal['id']}]]")
                    elif group not in listed_groups:
                        listed_groups.add(group)
                        lines.append("\t- Either,")
                        for index, proposal_id in enumerate(groups[group]):
                            selected = " (selected)" if index == 0 else ""
                            suffix = ", or" if index < len(groups[group]) - 1 else ""
                            lines.append(f"\t\t- [[{proposal_id}]]{selected}{suffix}")
                section = "\n".join(lines)
                solution["content"] = "\n".join(filter(None, (solution["content"], section)))

    return records


def _register_option_group(
    record: dict[str, str], solution_id: str, owners: dict[str, str]
) -> None:
    group = record.get("optionGroup")
    if group:
        owner = owners.setdefault(group, solution_id)
        if owner != solution_id:
            raise ValueError(
                f"OPTIONGROUP {group} belongs to multiple solution sets: {owner}, {solution_id}"
            )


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
    lines = markdown.splitlines()
    for index, line in enumerate(lines):
        section = BULLET_RE.match(line)
        if not section or not section.group(2).strip().startswith(section_name):
            continue

        base_indent = len(section.group(1).expandtabs())
        links = _extract_links(section.group(2))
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
            links.extend(_extract_links(child))
        return links
    return []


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
    option_group_owners: dict[str, str] = {}

    for file_path in _iter_markdown_files(notes_dir):
        source = file_path.read_text(encoding="utf-8", errors="replace")
        relative_path = file_path.relative_to(notes_dir)
        if relative_path.parts[0] in {"problems", "solutions"}:
            records = _parse_topic_markdown(source, file_path, relative_path.parts[0])
        else:
            note_id = file_path.stem
            records = [{"id": note_id, "type": "problem", "content": source}]

        current_solution_id = ""
        for record in records:
            note_id = record["id"]
            if note_id in seen_ids:
                raise ValueError(f"Duplicate note id: {note_id}")
            seen_ids.add(note_id)

            content = record["content"]
            if record["type"] == "solution":
                current_solution_id = note_id
                solutions[note_id] = {"id": note_id, "content": content}
            elif record["type"] == "component":
                _register_option_group(record, current_solution_id, option_group_owners)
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

    solution_ids = sorted(solutions)
    solution_metadata = {}
    for solution_id in solution_ids:
        component_ids = _extract_section_links(
            solutions[solution_id]["content"], "Proposals"
        )
        addresses = [
            address
            for component_id in component_ids
            if component_id in components
            for address in _extract_section_links(
                components[component_id]["content"], "Addresses"
            )
        ]
        solution_metadata[solution_id] = {
            "components": component_ids,
            "addresses": list(dict.fromkeys(addresses)),
        }
    component_links = {
        component_id: _extract_links(component["content"])
        for component_id, component in components.items()
    }
    ancestor_paths = _ancestor_paths(root_ids, node_ids, outbound)
    solution_color_list = list(SOLUTION_COLORS)
    solution_colors = {
        solution_id: solution_color_list[index % len(solution_color_list)]
        for index, solution_id in enumerate(solution_ids)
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
            solution_ids,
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
            for solution_id in solution_ids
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
    parser.add_argument("--entities", default=project_root / "pages" / "entities.md")
    parser.add_argument("--out", default=project_root / "site" / "data" / "graph.json")
    args = parser.parse_args()

    roots_path = Path(args.roots)
    root_ids = _extract_links(roots_path.read_text(encoding="utf-8", errors="replace"))

    graph = build_graph(
        Path(args.notes_dir),
        root_ids,
        Path(args.entities),
    )

    output_path = Path(args.out)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(graph, ensure_ascii=False), encoding="utf-8")

    foreword_path = Path(args.notes_dir) / "foreword.md"
    if foreword_path.exists():
        (output_path.parent / "foreword.md").write_text(
            foreword_path.read_text(encoding="utf-8", errors="replace"), encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
