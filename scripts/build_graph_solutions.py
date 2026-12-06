import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from build_graph import (
    _extract_links,
    _extract_section_links,
    _parse_topic_markdown,
    _register_option_group,
    _section_bullets,
)


SOLUTION_SET_PREFIX = "Solutions for problems in "
ASSET_BY_SOCIETAL_AREA = {
    "Core IT Systems": "core_it.svg",
    "Social Media": "culture_social_media.svg",
    "Civic Engagement Systems": "culture_civic_engagement.svg",
    "Economic Systems": "econ_economics.svg",
    "Education Systems": "edu_education.svg",
    "Healthcare Systems": "health_health.svg",
    "Legislative Systems": "gov_legislative.svg",
    "Executive Systems": "gov_executive.svg",
    "Judiciary Systems": "gov_judiciary.svg",
    "Records Management Systems": "gov_records_mgmt.svg",
    "National Defense Systems": "gov_defense.svg",
    "Public Security Systems": "gov_security.svg",
    "Energy Infrastructure Systems": "infra_energy.svg",
    "Water Infrastructure Systems": "infra_water.svg",
    "Waste Management Systems": "infra_waste_mgmt.svg",
    "Transport Systems": "infra_transport.svg",
    "Urban Development Systems": "infra_urban_dev.svg",
}
RELATION_TYPES = {
    "uses": "uses",
}
RELATION_PREFIX_RE = re.compile(r"^(" + "|".join(map(re.escape, RELATION_TYPES)) + r")\b(.*)$", re.IGNORECASE)


def build_solution_graph(
    solutions_dir: Path,
    assets_dir: Path,
    problem_ids: set[str],
) -> dict[str, Any]:
    sets_by_id: dict[str, dict[str, Any]] = {}
    proposals_by_id: dict[str, dict[str, Any]] = {}
    proposal_set_by_id: dict[str, str] = {}
    option_groups: dict[str, dict[str, Any]] = {}
    option_group_owners: dict[str, str] = {}

    for file_path in sorted(solutions_dir.rglob("*.md")):
        records = _parse_topic_markdown(
            file_path.read_text(encoding="utf-8", errors="replace"),
            file_path,
            "solutions",
            group_options=True,
        )
        current_set_id = None

        for record in records:
            if record["type"] == "solution":
                set_id = record["id"]
                if not set_id.startswith(SOLUTION_SET_PREFIX):
                    raise ValueError(
                        f"Solution set title must start with '{SOLUTION_SET_PREFIX}': {set_id}"
                    )
                if set_id in sets_by_id:
                    raise ValueError(f"Duplicate solution set: {set_id}")
                current_set_id = set_id
                sets_by_id[set_id] = {
                    "id": set_id,
                    "title": set_id.removeprefix(SOLUTION_SET_PREFIX),
                    "content": record["content"],
                    "proposals": [],
                }
            else:
                if current_set_id is None:
                    raise ValueError(f"Proposal has no solution set in {file_path}: {record['id']}")
                proposal_id = record["id"]
                if proposal_id in proposals_by_id:
                    raise ValueError(f"Duplicate proposal: {proposal_id}")
                _register_option_group(record, current_set_id, option_group_owners)
                proposal = {
                    "id": proposal_id,
                    "title": proposal_id,
                    "solutionSetId": current_set_id,
                    "content": record["content"],
                    "addresses": _extract_section_links(record["content"], "Addresses"),
                }
                if group := record.get("optionGroup"):
                    proposal["optionGroup"] = group
                    option_groups.setdefault(group, {
                        "id": group, "solutionSetId": current_set_id, "proposals": []
                    })["proposals"].append(proposal_id)
                proposals_by_id[proposal_id] = proposal
                proposal_set_by_id[proposal_id] = current_set_id
                sets_by_id[current_set_id]["proposals"].append(proposal_id)

    if not sets_by_id:
        raise ValueError(f"No solution sets found in {solutions_dir}")

    for area, asset_name in ASSET_BY_SOCIETAL_AREA.items():
        set_id = f"{SOLUTION_SET_PREFIX}{area}"
        if set_id in sets_by_id and not (assets_dir / asset_name).is_file():
            raise ValueError(f"Missing SVG asset for {set_id}: {assets_dir / asset_name}")
    unknown_areas = {
        set_id.removeprefix(SOLUTION_SET_PREFIX) for set_id in sets_by_id
    } - ASSET_BY_SOCIETAL_AREA.keys()
    if unknown_areas:
        raise ValueError(
            f"Missing SVG mappings for solution set areas: {', '.join(sorted(unknown_areas))}"
        )

    for proposal in proposals_by_id.values():
        invalid_addresses = [
            problem_id for problem_id in proposal["addresses"]
            if problem_id not in problem_ids
        ]
        if invalid_addresses:
            raise ValueError(
                f"Unknown problems addressed by {proposal['id']}: {', '.join(invalid_addresses)}"
            )

    edges: dict[tuple[str, str, str], set[tuple[str, tuple[str, ...]]]] = {}
    for proposal in proposals_by_id.values():
        details = _section_bullets(proposal["content"], "Details:")
        ancestors: list[tuple[int, set[str]]] = []
        for indent, bullet_text in details:
            while ancestors and ancestors[-1][0] >= indent:
                ancestors.pop()
            own_options = {
                target for target in _extract_links(bullet_text)
                if target in proposals_by_id and "optionGroup" in proposals_by_id[target]
            }
            required = tuple(sorted(
                own_options
                | {option for _, options in ancestors for option in options}
                | ({proposal["id"]} if "optionGroup" in proposal else set())
            ))
            ancestors.append((indent, own_options))
            relation = RELATION_PREFIX_RE.match(bullet_text)
            if not relation:
                continue
            relation_type = RELATION_TYPES[relation.group(1).lower()]
            targets = _extract_links(relation.group(2))
            for target_id in targets:
                if target_id in proposals_by_id:
                    target_set_id = proposal_set_by_id[target_id]
                elif target_id in sets_by_id:
                    target_set_id = target_id
                else:
                    raise ValueError(
                        f"Unknown solution reference in {proposal['id']}: [[{target_id}]]"
                    )

                source_set_id = proposal["solutionSetId"]
                if source_set_id != target_set_id:
                    edges.setdefault(
                        (source_set_id, target_set_id, relation_type), set()
                    ).add((proposal["id"], required))

    return {
        "solutionSets": [
            {
                **sets_by_id[set_id],
                "asset": (
                    "assets/"
                    + ASSET_BY_SOCIETAL_AREA[
                        set_id.removeprefix(SOLUTION_SET_PREFIX)
                    ]
                ),
            }
            for set_id in sorted(sets_by_id)
        ],
        "proposals": [
            proposals_by_id[proposal_id]
            for proposal_id in sorted(proposals_by_id)
        ],
        "optionGroups": list(option_groups.values()),
        "links": [
            {
                "source": source_id,
                "target": target_id,
                "type": relation_type,
                "proposals": sorted({proposal_id for proposal_id, _ in references}),
                "references": [
                    {"proposal": proposal_id, "requires": list(required)}
                    for proposal_id, required in sorted(references)
                ],
            }
            for (source_id, target_id, relation_type), references
            in sorted(edges.items())
        ],
    }


def main() -> int:
    project_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Build the solution relationship graph")
    parser.add_argument("--solutions-dir", default=project_root / "pages" / "solutions")
    parser.add_argument("--assets-dir", default=project_root / "site" / "assets")
    parser.add_argument("--problem-graph", default=project_root / "site" / "data" / "graph.json")
    parser.add_argument(
        "--out",
        default=project_root / "site" / "data" / "solutions_graph.json",
    )
    args = parser.parse_args()

    problem_graph = json.loads(
        Path(args.problem_graph).read_text(encoding="utf-8", errors="replace")
    )
    problem_ids = {node["id"] for node in problem_graph["nodes"]}
    graph = build_solution_graph(
        Path(args.solutions_dir),
        Path(args.assets_dir),
        problem_ids,
    )

    output_path = Path(args.out)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(graph, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
