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


def _encode_windows_invalid_chars_to_percent(s: str) -> str:
    out: list[str] = []
    for ch in s:
        if ch in _WIN_INVALID_CHARS:
            out.append(f"%{ord(ch):02X}")
        else:
            out.append(ch)
    return "".join(out)


def _iter_markdown_files(notes_dir: Path) -> list[Path]:
    exclude_dirs = {".git", ".github", "site", "scripts"}

    files: list[Path] = []
    for root, dirs, filenames in os.walk(notes_dir):
        root_path = Path(root)
        dirs[:] = [
            d
            for d in dirs
            if not d.startswith(".") and d not in exclude_dirs
        ]

        for filename in filenames:
            if not filename.lower().endswith(".md"):
                continue
            file_path = root_path / filename
            rel = file_path.relative_to(notes_dir)
            if rel.parts and rel.parts[0] in exclude_dirs:
                continue
            files.append(file_path)

    return sorted(files)


def _fix_markdown_file(path: Path) -> None:
    if path.suffix.lower() != '.md':
        return
        
    text = path.read_text(encoding="utf-8", errors="replace")
    if not text.lstrip().startswith(('-', '*', '+')) and text.strip():
        fixed_text = f"- {text}" if not text.startswith('\n') else f"-{text}"
        path.write_text(fixed_text, encoding="utf-8")


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _note_id_from_path(path: Path) -> str:
    return path.stem


def _strip_logseq_directives(markdown: str) -> str:
    """Remove LogSeq directives (id::, collapsed::, etc.) from markdown content."""
    lines = []
    for line in markdown.splitlines():
        stripped = line.strip()
        if stripped and "::" in stripped and re.match(r"^\w+::", stripped):
            continue
        lines.append(line)
    return "\n".join(lines)


def _indent_len(prefix: str) -> int:
    return len(prefix.replace("\t", "    "))


def _strip_parenthetical(s: str) -> str:
    s = s.strip()
    m = re.match(r"^(.*?)\s*\([^)]*\)\s*$", s)
    if m:
        s = m.group(1).strip()
    return s


def _parse_entities_md(markdown: str) -> tuple[list[dict], dict[str, Optional[str]]]:
    tree: list[dict] = []
    parent_by_name: dict[str, Optional[str]] = {}

    stack: list[tuple[int, dict]] = []

    for raw_line in markdown.splitlines():
        line = raw_line.rstrip("\n")
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("collapsed::"):
            continue
        if stripped.startswith("id::"):
            continue

        m = _BULLET_RE.match(line)
        if not m:
            continue

        indent = _indent_len(m.group(1))
        name = m.group(2).strip()
        if not name:
            continue

        if name in parent_by_name:
            raise ValueError(f"Duplicate entity name detected in Entities.md: {name}")

        node = {"name": name, "children": []}

        while stack and indent <= stack[-1][0]:
            stack.pop()

        if stack:
            parent_node = stack[-1][1]
            parent_node["children"].append(node)
            parent_by_name[name] = parent_node["name"]
        else:
            tree.append(node)
            parent_by_name[name] = None

        stack.append((indent, node))

    return tree, parent_by_name


def _expand_entities_with_ancestors(entities: set[str], parent_by_name: dict[str, Optional[str]]) -> set[str]:
    out = set(entities)
    for e in list(out):
        cur = e
        while True:
            parent = parent_by_name.get(cur)
            if not parent:
                break
            out.add(parent)
            cur = parent
    return out


def _extract_affected_entities(markdown: str) -> list[str]:
    lines = markdown.splitlines()
    for i, line in enumerate(lines):
        m = _BULLET_RE.match(line)
        if not m:
            continue

        bullet_text = m.group(2).strip()
        if bullet_text != "Affected entities:":
            continue

        base_indent = _indent_len(m.group(1))
        entities: list[str] = []
        child_indent: Optional[int] = None

        j = i + 1
        while j < len(lines):
            line2 = lines[j]

            if not line2.strip():
                j += 1
                continue

            m2 = _BULLET_RE.match(line2)
            if not m2:
                if _indent_len(line2[: len(line2) - len(line2.lstrip(" \t"))]) <= base_indent:
                    break
                j += 1
                continue

            indent2 = _indent_len(m2.group(1))
            if indent2 <= base_indent:
                break

            if child_indent is None:
                child_indent = indent2

            if indent2 != child_indent:
                j += 1
                continue

            item = _strip_parenthetical(m2.group(2))
            if item:
                entities.append(item)
            j += 1

        return entities

    return []


def _extract_links(markdown: str) -> list[str]:
    targets: list[str] = []
    for m in LINK_RE.finditer(markdown):
        target = m.group(1).strip()
        if target.lower().endswith(".md"):
            target = target[:-3]
        if target:
            targets.append(target)
    return targets


def build_graph(
    notes_dir: Path,
    root_ids: list[str],
    exclude_ids: set[str],
    entities_path: Path,
) -> dict:
    md_files = _iter_markdown_files(notes_dir)

    if not entities_path.exists():
        raise ValueError(f"Entities file not found: {entities_path}")

    entity_tree, entity_parent_by_name = _parse_entities_md(_read_text(entities_path))
    entity_names = set(entity_parent_by_name.keys())

    nodes_by_id: dict[str, dict] = {}
    duplicate_ids: dict[str, list[str]] = {}

    for file_path in md_files:
        note_id = _note_id_from_path(file_path)
        if note_id in exclude_ids:
            continue
        if note_id in nodes_by_id:
            duplicate_ids.setdefault(note_id, [nodes_by_id[note_id]["path"]]).append(str(file_path))
            continue

        content = _read_text(file_path)
        explicit_entities = _extract_affected_entities(content)
        invalid = [e for e in explicit_entities if e not in entity_names]
        if invalid:
            raise ValueError(
                "Invalid affected entities in note "
                + note_id
                + ": "
                + ", ".join(invalid)
            )

        expanded = _expand_entities_with_ancestors(set(explicit_entities), entity_parent_by_name)
        nodes_by_id[note_id] = {
            "id": note_id,
            "title": note_id,
            "content": _strip_logseq_directives(content),
            "affectedEntities": sorted(expanded, key=str.lower),
            "path": str(file_path.relative_to(notes_dir)),
        }

    if duplicate_ids:
        msg_lines = ["Duplicate note ids detected (filename collisions):"]
        for note_id, paths in sorted(duplicate_ids.items()):
            msg_lines.append(f"- {note_id}: {', '.join(paths)}")
        raise ValueError("\n".join(msg_lines))

    all_ids = set(nodes_by_id.keys())

    missing_roots = [r for r in root_ids if r not in all_ids]
    if missing_roots:
        raise ValueError(
            "Root ids not found as note filenames: " + ", ".join(missing_roots)
        )

    links: list[dict] = []
    inbound: dict[str, list[str]] = {note_id: [] for note_id in all_ids}
    outbound: dict[str, list[str]] = {note_id: [] for note_id in all_ids}

    missing_links: dict[str, set[str]] = {}

    for note_id, node in nodes_by_id.items():
        targets = _extract_links(node["content"])
        for target in targets:
            resolved = target
            if resolved not in all_ids:
                encoded = _encode_windows_invalid_chars_to_percent(resolved)
                if encoded in all_ids:
                    resolved = encoded
                else:
                    missing_links.setdefault(note_id, set()).add(target)
                    continue
            links.append({"source": note_id, "target": resolved})
            outbound[note_id].append(resolved)
            inbound[resolved].append(note_id)

    if missing_links:
        msg_lines = ["Missing linked notes detected (failing build):"]
        for src, targets in sorted(missing_links.items()):
            for t in sorted(targets):
                msg_lines.append(f"- {src} -> [[{t}]]")
        raise ValueError("\n".join(msg_lines))

    nodes = [
        {
            "id": n["id"],
            "title": n["title"],
            "content": n["content"],
            "affectedEntities": n["affectedEntities"],
        }
        for n in sorted(nodes_by_id.values(), key=lambda x: x["id"].lower())
    ]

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
    parser = argparse.ArgumentParser()
    parser.add_argument("--notes-dir", type=str, default=".")
    parser.add_argument("--roots", type=str, default=str(Path("site") / "roots.json"))
    parser.add_argument("--exclude", type=str, default=str(Path("site") / "exclude.json"))
    parser.add_argument("--entities", type=str, default="Entities.md")
    parser.add_argument("--out", type=str, default=str(Path("site") / "data" / "graph.json"))
    args = parser.parse_args()

    notes_dir = Path(args.notes_dir).resolve()
    
    for file_path in _iter_markdown_files(notes_dir):
        _fix_markdown_file(file_path)
        
    roots_path = Path(args.roots).resolve()
    exclude_path = Path(args.exclude).resolve()
    entities_path = Path(args.entities).resolve()
    out_path = Path(args.out).resolve()

    try:
        root_ids = json.loads(_read_text(roots_path))
    except Exception as e:
        raise ValueError(f"Failed to read roots list from {roots_path}: {e}")

    if not isinstance(root_ids, list) or not all(isinstance(x, str) for x in root_ids):
        raise ValueError("roots.json must be a JSON array of strings")

    exclude_ids: set[str] = set()
    if exclude_path.exists():
        try:
            exclude_list = json.loads(_read_text(exclude_path))
        except Exception as e:
            raise ValueError(f"Failed to read exclude list from {exclude_path}: {e}")
        if not isinstance(exclude_list, list) or not all(isinstance(x, str) for x in exclude_list):
            raise ValueError("exclude.json must be a JSON array of strings")
        exclude_ids = set(exclude_list)

    graph = build_graph(
        notes_dir=notes_dir,
        root_ids=root_ids,
        exclude_ids=exclude_ids,
        entities_path=entities_path,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(graph, ensure_ascii=False), encoding="utf-8")

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as e:
        print(str(e), file=sys.stderr)
        raise SystemExit(1)
