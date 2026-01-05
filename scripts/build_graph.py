import argparse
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


def build_graph(notes_dir: Path, root_ids: list[str], exclude_ids: set[str], entities_path: Path) -> dict:
    """Build knowledge graph from markdown files."""
    md_files = _iter_markdown_files(notes_dir)
    
    if not entities_path.exists():
        raise ValueError(f"Entities file not found: {entities_path}")

    entity_tree, entity_parent_by_name = _parse_entities_md(
        entities_path.read_text(encoding="utf-8", errors="replace")
    )
    entity_names = set(entity_parent_by_name.keys())

    # Parse all markdown files into nodes
    nodes_by_id: dict[str, dict] = {}
    for file_path in md_files:
        note_id = file_path.stem
        if note_id in exclude_ids or note_id in nodes_by_id:
            continue

        content = file_path.read_text(encoding="utf-8", errors="replace")
        explicit_entities = _extract_affected_entities(content)
        
        invalid = [e for e in explicit_entities if e not in entity_names]
        if invalid:
            raise ValueError(f"Invalid entities in {note_id}: {', '.join(invalid)}")

        expanded = _expand_entities_with_ancestors(set(explicit_entities), entity_parent_by_name)
        nodes_by_id[note_id] = {
            "id": note_id,
            "title": note_id,
            "content": _strip_logseq_directives(content),
            "affectedEntities": sorted(expanded, key=str.lower),
        }

    all_ids = set(nodes_by_id.keys())
    missing_roots = [r for r in root_ids if r not in all_ids]
    if missing_roots:
        raise ValueError(f"Root ids not found: {', '.join(missing_roots)}")

    # Build links
    links, inbound, outbound = [], {id: [] for id in all_ids}, {id: [] for id in all_ids}
    missing_links: dict[str, set[str]] = {}

    def _encode_windows_chars(s: str) -> str:
        return "".join(f"%{ord(ch):02X}" if ch in _WIN_INVALID_CHARS else ch for ch in s)

    for note_id, node in nodes_by_id.items():
        for target in _extract_links(node["content"]):
            resolved = target if target in all_ids else _encode_windows_chars(target)
            if resolved not in all_ids:
                missing_links.setdefault(note_id, set()).add(target)
                continue
            links.append({"source": note_id, "target": resolved})
            outbound[note_id].append(resolved)
            inbound[resolved].append(note_id)

    if missing_links:
        msgs = ["Missing linked notes:"]
        for src, targets in sorted(missing_links.items()):
            for t in sorted(targets):
                msgs.append(f"- {src} -> [[{t}]]")
        raise ValueError("\n".join(msgs))

    # Compute assigned root for each node (closest root via BFS)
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
    
    assigned_root_by_node = {}
    for node_id in all_ids:
        best_root = None
        best_dist = float('inf')
        for root_id in root_ids:
            dist = root_distances[root_id].get(node_id, float('inf'))
            if dist < best_dist:
                best_dist = dist
                best_root = root_id
        assigned_root_by_node[node_id] = best_root
    
    # Compute hierarchical ancestor paths based on outbound hierarchy from roots
    # For each node, trace the primary path from its assigned root downward
    ancestor_path_by_node = {}
    for node_id in all_ids:
        root_id = assigned_root_by_node[node_id]
        if not root_id:
            ancestor_path_by_node[node_id] = [node_id]
            continue
        
        # BFS forward from root to find the shortest path to this node
        parent_map = {root_id: None}
        queue = [root_id]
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
    
    nodes = [{"id": n["id"], "title": n["title"], "content": n["content"], 
              "affectedEntities": n["affectedEntities"],
              "assignedRoot": assigned_root_by_node.get(n["id"]),
              "subtreeRoot": ancestor_path_by_node.get(n["id"], [n["id"]])[1] if len(ancestor_path_by_node.get(n["id"], [])) > 1 else n["id"],
              "ancestorPath": ancestor_path_by_node.get(n["id"], [n["id"]])}
             for n in sorted(nodes_by_id.values(), key=lambda x: x["id"].lower())]

    for k in inbound:
        inbound[k] = sorted(set(inbound[k]), key=str.lower)
    for k in outbound:
        outbound[k] = sorted(set(outbound[k]), key=str.lower)

    return {
        "nodes": nodes,
        "links": links,
        "roots": root_ids,
        "inbound": inbound,
        "outbound": outbound,
        "entityTree": entity_tree,
    }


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
