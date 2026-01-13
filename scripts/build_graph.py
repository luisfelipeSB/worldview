import argparse
import colorsys
import json
import os
import re
import sys
from pathlib import Path
from typing import Optional


LINK_RE = re.compile(r"\[\[([^\[\]]+?)\]\]")
_BULLET_RE = re.compile(r"^([ \t]*)[-*+]\s+(.*?)\s*$")
_WIN_INVALID_CHARS = {":", "\\\\", "/", "*", "?", '"', "<", ">", "|"}


def _iter_markdown_files(notes_dir: Path) -> list[Path]:
    """Find all markdown files, excluding standard directories."""
    exclude_dirs = {".git", ".github", "site", "scripts"}
    return sorted([
        f for f in notes_dir.rglob("*.md")
        if not any(p.startswith(".") or p in exclude_dirs for p in f.relative_to(notes_dir).parts)
    ])


def _fix_markdown_file(path: Path) -> None:
    """Ensure markdown file starts with a bullet point."""
    text = path.read_text(encoding="utf-8", errors="replace")
    if text.strip() and not text.lstrip().startswith(('-', '*', '+')):
        fixed = f"- {text}" if not text.startswith('\n') else f"-{text}"
        path.write_text(fixed, encoding="utf-8")


def _strip_logseq_directives(markdown: str) -> str:
    """Remove LogSeq directives (id::, collapsed::, etc.)."""
    return "\n".join(
        line for line in markdown.splitlines()
        if not (line.strip() and "::" in line and re.match(r"^\w+::", line.strip()))
    )


def _parse_entities_md(markdown: str) -> tuple[list[dict], dict[str, Optional[str]]]:
    """Parse entity hierarchy from markdown with nested bullets."""
    tree, parent_by_name = [], {}
    stack: list[tuple[int, dict]] = []

    for line in markdown.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("collapsed::") or stripped.startswith("id::"):
            continue

        m = _BULLET_RE.match(line)
        if not m:
            continue

        indent = len(m.group(1).expandtabs())
        name = m.group(2).strip()
        if not name or name in parent_by_name:
            if name in parent_by_name:
                raise ValueError(f"Duplicate entity: {name}")
            continue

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


def _expand_entities_with_ancestors(entities: set[str], parent_by_name: dict[str, Optional[str]]) -> set[str]:
    """Add all ancestor entities to the set."""
    out = set(entities)
    for e in list(out):
        while parent := parent_by_name.get(e):
            out.add(parent)
            e = parent
    return out


def _extract_affected_entities(markdown: str) -> list[str]:
    """Extract entities from 'Affected entities:' section."""
    lines = markdown.splitlines()
    for i, line in enumerate(lines):
        m = _BULLET_RE.match(line)
        if not m or m.group(2).strip() != "Affected entities:":
            continue

        base_indent = len(m.group(1).expandtabs())
        entities, child_indent = [], None
        
        for line2 in lines[i + 1:]:
            if not line2.strip():
                continue
            m2 = _BULLET_RE.match(line2)
            if not m2:
                if len(line2[: len(line2) - len(line2.lstrip())].expandtabs()) <= base_indent:
                    break
                continue
            
            indent2 = len(m2.group(1).expandtabs())
            if indent2 <= base_indent:
                break
            if child_indent is None:
                child_indent = indent2
            if indent2 == child_indent:
                item = re.sub(r"\s*\([^)]*\)\s*$", "", m2.group(2).strip()).strip()
                if item:
                    entities.append(item)

        return entities
    return []


def _extract_links(markdown: str) -> list[str]:
    """Extract all [[...]] links."""
    return [
        m.group(1).strip().removesuffix(".md")
        for m in LINK_RE.finditer(markdown)
        if m.group(1).strip()
    ]


def _mix_oklch(colors: list[str]) -> str:
    """Mix colors in OKLch color space (simplified approximation)."""
    if not colors:
        return "#888888"
    
    # Convert hex to RGB then to HSL for simplified mixing
    # (Full OKLch would require external library, but this approximation is close)
    rgb_values = []
    for color in colors:
        color = color.lstrip('#')
        r = int(color[0:2], 16) / 255.0
        g = int(color[2:4], 16) / 255.0
        b = int(color[4:6], 16) / 255.0
        rgb_values.append((r, g, b))
    
    # Average RGB values
    avg_r = sum(r for r, g, b in rgb_values) / len(rgb_values)
    avg_g = sum(g for r, g, b in rgb_values) / len(rgb_values)
    avg_b = sum(b for r, g, b in rgb_values) / len(rgb_values)
    
    # Convert back to hex
    return f"#{int(avg_r * 255):02x}{int(avg_g * 255):02x}{int(avg_b * 255):02x}"


def _lighten_color(hex_color: str, amount: float) -> str:
    """Lighten or darken a color by adjusting lightness."""
    color = hex_color.lstrip('#')
    r = int(color[0:2], 16) / 255.0
    g = int(color[2:4], 16) / 255.0
    b = int(color[4:6], 16) / 255.0
    
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    
    # Adjust lightness (clamp to valid range)
    l = max(0.2, min(0.95, l + amount))
    
    r, g, b = colorsys.hls_to_rgb(h, l, s)
    return f"#{int(r * 255):02x}{int(g * 255):02x}{int(b * 255):02x}"


def _compute_colors(graph: dict) -> None:
    """Compute and embed colors in graph based on structure."""
    nodes = graph.get("nodes", [])
    roots = graph.get("roots", [])
    inbound = graph.get("inbound", {})
    
    # D3 color palette (simplified Tableau10)
    palette = [
        "#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd",
        "#8c564b", "#e377c2", "#7f7f7f", "#bcbd22", "#17becf"
    ]
    
    node_by_id = {n["id"]: n for n in nodes}
    color_by_id = {}
    is_root = set(roots)
    
    # Step 1: Color root nodes
    for i, root_id in enumerate(roots):
        color_by_id[root_id] = palette[i % len(palette)]
    
    # Step 2: Identify and shade subtree roots
    # Subtree root = ancestorPath[1] (direct child of root)
    subtree_roots = set()
    for node in nodes:
        path = node.get("ancestorPath", [])
        if len(path) > 1:
            sr = path[1]  # Direct child of root
            if sr != node["id"] and sr not in is_root:
                subtree_roots.add(sr)
    
    # Group subtree roots by their parent root
    subtree_roots_by_parent = {}
    for sr in subtree_roots:
        node = node_by_id.get(sr)
        path = node.get("ancestorPath", []) if node else []
        main_root_id = path[0] if path else None
        if main_root_id not in subtree_roots_by_parent:
            subtree_roots_by_parent[main_root_id] = []
        subtree_roots_by_parent[main_root_id].append(sr)
    
    # Shade subtree roots with per-root indexing
    for main_root_id, srs in subtree_roots_by_parent.items():
        base_color = color_by_id.get(main_root_id, "#666666")
        for i, sr in enumerate(sorted(srs)):
            # Create a shade of the parent root's color
            lighten_amount = ((i % 3) - 1) * 0.12  # -0.12, 0, or 0.12
            shaded_color = _lighten_color(base_color, lighten_amount)
            color_by_id[sr] = shaded_color
    
    # Step 3: Color remaining nodes by mixing parent colors
    # Use iterative approach to handle nodes waiting for parents to be colored
    max_passes = len(nodes)
    for _ in range(max_passes):
        colored_any = False
        
        for node in nodes:
            node_id = node["id"]
            if node_id in color_by_id:
                continue
            
            parent_ids = [pid for pid in inbound.get(node_id, []) if pid != node_id]
            
            if not parent_ids:
                color_by_id[node_id] = "#888888"
                colored_any = True
            else:
                # Check if all parents are colored
                if all(pid in color_by_id for pid in parent_ids):
                    parent_colors = [color_by_id.get(pid, "#888888") for pid in parent_ids]
                    color_by_id[node_id] = _mix_oklch(parent_colors)
                    colored_any = True
        
        if not colored_any:
            break
    
    # Final fallback pass: color any remaining nodes (e.g., in cycles)
    for _ in range(max_passes):
        colored_any = False
        
        for node in nodes:
            node_id = node["id"]
            if node_id in color_by_id:
                continue
            
            parent_ids = [pid for pid in inbound.get(node_id, []) if pid != node_id]
            colored_parents = [pid for pid in parent_ids if pid in color_by_id]
            
            if colored_parents:
                parent_colors = [color_by_id[pid] for pid in colored_parents]
                color_by_id[node_id] = _mix_oklch(parent_colors)
                colored_any = True
        
        if not colored_any:
            break
    
    # Safety pass: ensure all nodes have a color
    for node in nodes:
        if node["id"] not in color_by_id:
            color_by_id[node["id"]] = "#888888"
    
    # Assign colors to nodes
    for node in nodes:
        node["color"] = color_by_id.get(node["id"], "#888888")
        path = node.get("ancestorPath", [])
        main_root_id = path[0] if path else None
        node["rootColor"] = color_by_id.get(main_root_id, "#888888") if main_root_id in is_root else "#888888"


def _extract_section_links(markdown: str, section_name: str) -> list[str]:
    """Extract links from a specific section (e.g., 'Addresses', 'Components')."""
    lines = markdown.splitlines()
    section_start = None
    base_indent = None
    
    for i, line in enumerate(lines):
        m = _BULLET_RE.match(line)
        if not m or not m.group(2).strip().startswith(section_name):
            continue
        section_start = i
        base_indent = len(m.group(1).expandtabs())
        break
    
    if section_start is None:
        return []
    
    links = []
    for line in lines[section_start + 1:]:
        if not line.strip():
            continue
        m = _BULLET_RE.match(line)
        if not m:
            indent = len(line[:len(line) - len(line.lstrip())].expandtabs())
            if indent <= base_indent:
                break
            continue
        
        indent = len(m.group(1).expandtabs())
        if indent <= base_indent:
            break
        
        text = m.group(2).strip()
        extracted = _extract_links(text)
        links.extend(extracted)
    
    return links


def build_graph(notes_dir: Path, root_ids: list[str], exclude_ids: set[str], entities_path: Path) -> dict:
    """Build knowledge graph from markdown files."""
    md_files = _iter_markdown_files(notes_dir)
    
    if not entities_path.exists():
        raise ValueError(f"Entities file not found: {entities_path}")

    entity_tree, entity_parent_by_name = _parse_entities_md(
        entities_path.read_text(encoding="utf-8", errors="replace")
    )
    entity_names = set(entity_parent_by_name.keys())

    # Parse all markdown files into nodes, solutions, and components
    nodes_by_id: dict[str, dict] = {}
    solutions_by_id: dict[str, dict] = {}
    components_by_id: dict[str, dict] = {}
    
    for file_path in md_files:
        note_id = file_path.stem
        if note_id in exclude_ids or note_id in nodes_by_id:
            continue

        content = file_path.read_text(encoding="utf-8", errors="replace")
        
        # Classify by naming convention
        if note_id.startswith("Solution - "):
            # This is a solution
            solutions_by_id[note_id] = {
                "id": note_id,
                "title": note_id,
                "content": _strip_logseq_directives(content),
            }
        elif note_id.startswith("{") and note_id.endswith("}"):
            # This is a component
            components_by_id[note_id] = {
                "id": note_id,
                "title": note_id,
                "content": _strip_logseq_directives(content),
            }
        else:
            # This is a regular problem node
            # Check for empty content
            stripped_content = _strip_logseq_directives(content).strip()
            if not stripped_content:
                raise ValueError(f"Empty note: {note_id}")
            
            explicit_entities = _extract_affected_entities(content)
            
            invalid = [e for e in explicit_entities if e not in entity_names]
            if invalid:
                raise ValueError(f"Invalid entities in {note_id}: {', '.join(invalid)}")

            expanded = _expand_entities_with_ancestors(set(explicit_entities), entity_parent_by_name)
            nodes_by_id[note_id] = {
                "id": note_id,
                "title": note_id,
                "content": stripped_content,
                "affectedEntities": sorted(expanded, key=str.lower),
            }

    all_ids = set(nodes_by_id.keys()) | set(solutions_by_id.keys()) | set(components_by_id.keys())
    missing_roots = [r for r in root_ids if r not in all_ids]
    if missing_roots:
        raise ValueError(f"Root ids not found: {', '.join(missing_roots)}")

    # Build links (for problems and solutions)
    links, inbound, outbound = [], {id: [] for id in nodes_by_id.keys()}, {id: [] for id in nodes_by_id.keys()}
    missing_links: dict[str, set[str]] = {}

    def _encode_windows_chars(s: str) -> str:
        return "".join(f"%{ord(ch):02X}" if ch in _WIN_INVALID_CHARS else ch for ch in s)

    # Extract links from problem nodes
    for note_id, node in nodes_by_id.items():
        for target in _extract_links(node["content"]):
            resolved = target if target in all_ids else _encode_windows_chars(target)
            if resolved not in all_ids:
                missing_links.setdefault(note_id, set()).add(target)
                continue
            if resolved in nodes_by_id:  # Only add edges between problems
                links.append({"source": note_id, "target": resolved})
                outbound[note_id].append(resolved)
                inbound[resolved].append(note_id)

    # Extract links from solutions and components (for reference tracking)
    for sol_id, sol in solutions_by_id.items():
        for target in _extract_links(sol["content"]):
            resolved = target if target in all_ids else _encode_windows_chars(target)
            if resolved not in all_ids:
                missing_links.setdefault(sol_id, set()).add(target)
    
    for comp_id, comp in components_by_id.items():
        for target in _extract_links(comp["content"]):
            resolved = target if target in all_ids else _encode_windows_chars(target)
            if resolved not in all_ids:
                missing_links.setdefault(comp_id, set()).add(target)

    if missing_links:
        msgs = ["Missing linked notes:"]
        for src, targets in sorted(missing_links.items()):
            for t in sorted(targets):
                msgs.append(f"- {src} -> [[{t}]]")
        raise ValueError("\n".join(msgs))

    # Extract solution metadata
    solution_metadata = {}
    for sol_id, sol in solutions_by_id.items():
        addresses = _extract_section_links(sol["content"], "Addresses")
        components = _extract_section_links(sol["content"], "Components")
        solution_metadata[sol_id] = {
            "addresses": addresses,
            "components": components,
        }
    
    # Extract component references (which other components each links to)
    component_links = {}
    for comp_id, comp in components_by_id.items():
        component_links[comp_id] = _extract_links(comp["content"])

    # Compute hierarchical ancestor paths based on outbound hierarchy from roots
    def bfs_distances(start_id: str) -> dict[str, int]:
        """BFS to find distance from start_id to all reachable nodes."""
        dist = {start_id: 0}
        queue = [start_id]
        for current in queue:
            for neighbor in outbound.get(current, []):
                if neighbor not in dist:
                    dist[neighbor] = dist[current] + 1
                    queue.append(neighbor)
        return dist
    
    root_distances = {root_id: bfs_distances(root_id) for root_id in root_ids}
    
    ancestor_path_by_node = {}
    for node_id in nodes_by_id.keys():
        # Find closest root for this node
        best_root = None
        best_dist = float('inf')
        for root_id in root_ids:
            dist = root_distances[root_id].get(node_id, float('inf'))
            if dist < best_dist:
                best_dist = dist
                best_root = root_id
        
        if not best_root:
            ancestor_path_by_node[node_id] = [node_id]
            continue
        
        # BFS forward from root to find the shortest path to this node
        parent_map = {best_root: None}
        queue = [best_root]
        for current in queue:
            if current == node_id:
                break
            for child in outbound.get(current, []):
                if child not in parent_map:
                    parent_map[child] = current
                    queue.append(child)
        
        # Reconstruct path from root to node using parent_map
        path = []
        current = node_id
        while current is not None:
            path.insert(0, current)
            current = parent_map.get(current)
        ancestor_path_by_node[node_id] = path
    
    # Assign colors to solutions
    solution_colors = {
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
    solution_color_list = list(solution_colors.keys())
    solution_id_to_color = {}
    for i, sol_id in enumerate(sorted(solutions_by_id.keys())):
        solution_id_to_color[sol_id] = solution_color_list[i % len(solution_color_list)]
    
    # Build nodes with precomputed parent and solution references HTML
    nodes = []
    for n in sorted(nodes_by_id.values(), key=lambda x: x["id"].lower()):
        node = {
            "id": n["id"],
            "title": n["title"],
            "content": n["content"],
            "affectedEntities": n["affectedEntities"],
            "ancestorPath": ancestor_path_by_node.get(n["id"], [n["id"]])
        }
        
        # Find solutions that address this problem
        addressing_solutions = [sol_id for sol_id, meta in solution_metadata.items() if n["id"] in meta["addresses"]]
        node["addressingSolutionIds"] = addressing_solutions
        
        # Precompute addressed by HTML
        if addressing_solutions:
            solution_items = "".join(f"<li>[[{sol_id}]]</li>" for sol_id in addressing_solutions)
            node["addressedByHtml"] = f"<ul><li>Addressed by:<ul>{solution_items}</ul></li></ul>"
        else:
            node["addressedByHtml"] = ""
        
        # Precompute parent references HTML
        parent_ids = inbound.get(n["id"], [])
        if parent_ids:
            parent_items = "".join(f"<li>[[{parent_id}]]</li>" for parent_id in parent_ids)
            node["parentReferencesHtml"] = f"<ul><li>Influenced by:<ul>{parent_items}</ul></li></ul>"
        else:
            node["parentReferencesHtml"] = ""
        
        nodes.append(node)

    # Append Solutions index to README node
    readme_node = next((n for n in nodes if n["id"] == "README"), None)
    readme_node["content"] += "\n<br><br>\n---\n<br>\n"
    if readme_node:
        solutions_by_count = sorted(
            solutions_by_id.keys(),
            key=lambda sol_id: len(solution_metadata[sol_id]["addresses"]),
            reverse=True
        )
        
        solution_links = "\n".join(f"| [[{sol_id}]] |" for sol_id in solutions_by_count)
        solutions_index = f"\n\n| <h3>Solutions index</h3> |\n|---|\n{solution_links}"
        readme_node["content"] += solutions_index

    for k in inbound:
        inbound[k] = sorted(set(inbound[k]), key=str.lower)
    for k in outbound:
        outbound[k] = sorted(set(outbound[k]), key=str.lower)

    # Build the graph structure
    graph = {
        "nodes": nodes,
        "links": links,
        "roots": root_ids,
        "inbound": inbound,
        "outbound": outbound,
        "entityTree": entity_tree,
        "solutions": [
            {
                "id": sol_id,
                "title": sol_id,
                "content": solutions_by_id[sol_id]["content"],
                "color": solution_id_to_color[sol_id],
                "components": solution_metadata[sol_id]["components"],
                "addresses": solution_metadata[sol_id]["addresses"],
            }
            for sol_id in sorted(solutions_by_id.keys())
        ],
        "components": [
            {
                "id": comp_id,
                "title": comp_id,
                "content": components_by_id[comp_id]["content"],
                "links": component_links.get(comp_id, []),
            }
            for comp_id in sorted(components_by_id.keys())
        ],
    }
    
    # Compute and embed colors
    _compute_colors(graph)
    
    return graph


def main() -> int:
    """Parse notes and generate knowledge graph."""
    script_dir = Path(__file__).parent.resolve()
    project_root = script_dir.parent
    
    parser = argparse.ArgumentParser(description="Build knowledge graph from markdown notes")
    parser.add_argument("--notes-dir", default=str(project_root / "pages"))
    parser.add_argument("--roots", default=str(project_root / "pages" / "contents.md"))
    parser.add_argument("--exclude", default=str(project_root / "site" / "exclude.json"))
    parser.add_argument("--entities", default=str(project_root / "pages" / "Entities.md"))
    parser.add_argument("--out", default=str(project_root / "site" / "data" / "graph.json"))
    args = parser.parse_args()

    notes_dir = Path(args.notes_dir).resolve()
    for file_path in _iter_markdown_files(notes_dir):
        _fix_markdown_file(file_path)
    
    roots_path = Path(args.roots).resolve()
    try:
        root_ids = _extract_links(roots_path.read_text(encoding="utf-8", errors="replace"))
    except Exception as e:
        raise ValueError(f"Failed to read roots from {roots_path}: {e}")

    exclude_ids = set()
    exclude_path = Path(args.exclude).resolve()
    if exclude_path.exists():
        try:
            exclude_ids = set(json.loads(exclude_path.read_text(encoding="utf-8", errors="replace")))
        except Exception as e:
            raise ValueError(f"Failed to read exclude list from {exclude_path}: {e}")

    graph = build_graph(
        notes_dir=notes_dir,
        root_ids=root_ids,
        exclude_ids=exclude_ids,
        entities_path=Path(args.entities).resolve(),
    )

    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(graph, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as e:
        print(str(e), file=sys.stderr)
        raise SystemExit(1)
