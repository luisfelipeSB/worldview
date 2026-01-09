#!/usr/bin/env python3
"""Compute and embed node colors in graph.json based on graph structure."""

import argparse
import colorsys
import json
import math
from pathlib import Path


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


def color_graph(graph_json_path: Path) -> None:
    """Read graph, compute colors, and write back to file."""
    # Read the graph
    graph = json.loads(graph_json_path.read_text(encoding="utf-8"))
    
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
    
    # Write the modified graph back
    graph_json_path.write_text(json.dumps(graph, ensure_ascii=False), encoding="utf-8")


def main() -> int:
    """Compute and embed colors in graph.json."""
    script_dir = Path(__file__).parent.resolve()
    project_root = script_dir.parent
    
    parser = argparse.ArgumentParser(description="Compute and embed colors in graph.json")
    parser.add_argument("--graph", default=str(project_root / "site" / "data" / "graph.json"))
    args = parser.parse_args()
    
    graph_path = Path(args.graph).resolve()
    if not graph_path.exists():
        print(f"Error: Graph file not found: {graph_path}", file=__import__("sys").stderr)
        return 1
    
    try:
        color_graph(graph_path)
        print(f"Colors embedded in {graph_path}")
        return 0
    except Exception as e:
        print(f"Error: {e}", file=__import__("sys").stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
