"""여러 핵심 발명자/연구자의 포트폴리오를 비교하는 집계 계층."""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any


def compare(results: list[dict[str, Any]]) -> dict[str, Any]:
    targets = []
    ipc_targets: dict[str, set[str]] = defaultdict(set)
    collaborator_targets: dict[str, set[str]] = defaultdict(set)
    organization_targets: dict[str, set[str]] = defaultdict(set)
    collective_years: Counter[str] = Counter()

    for result in results:
        name = str(result.get("profile") or "미상")
        intel = result.get("intelligence") or {}
        summary = result.get("summary_confirmed") or {}
        top_ipc = [row[0] for row in summary.get("ipc", [])[:10]]
        top_orgs = [row[0] for row in summary.get("applicants", [])[:10]]
        collaborators = [row[0] for row in result.get("colleagues", [])[:20]]
        for code in top_ipc:
            ipc_targets[code].add(name)
        for person in collaborators:
            collaborator_targets[person].add(name)
        for org in top_orgs:
            organization_targets[org].add(name)
        collective_years.update({str(year): count for year, count in summary.get("years", [])})
        targets.append({
            "name": name,
            "confirmed_patents": len(result.get("confirmed", [])),
            "review_patents": len(result.get("review", [])),
            "top_ipc": top_ipc[:5],
            "top_organizations": top_orgs[:3],
            "change_points": [x.get("year") for x in intel.get("change_points", [])],
            "emerging_topics": [x.get("topic") for x in intel.get("emerging_topics", [])[:5]],
            "data_quality": (intel.get("data_quality") or {}).get("overall", 0),
        })

    def shared(mapping: dict[str, set[str]], minimum: int = 2) -> list[dict[str, Any]]:
        rows = [
            {"item": item, "targets": sorted(names), "target_count": len(names)}
            for item, names in mapping.items() if len(names) >= minimum
        ]
        return sorted(rows, key=lambda x: (-x["target_count"], x["item"]))

    exclusive = [
        {"ipc": code, "target": next(iter(names))}
        for code, names in ipc_targets.items() if len(names) == 1
    ]
    return {
        "targets": targets,
        "shared_technologies": shared(ipc_targets),
        "shared_collaborators": shared(collaborator_targets),
        "shared_organizations": shared(organization_targets),
        "exclusive_technologies": sorted(exclusive, key=lambda x: (x["target"], x["ipc"])),
        "collective_timeline": [[year, collective_years[year]] for year in sorted(collective_years)],
        "interpretation": (
            "공통 IPC·협업자·출원인은 공개 포트폴리오의 접점을 뜻하며 실제 공동 프로젝트를 단정하지 않습니다. "
            "독점 IPC는 입력한 대상 집합 내부의 상대적 공백/차별 신호입니다."
        ),
    }
