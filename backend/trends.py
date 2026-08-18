"""근거 추적형 기술개발 트렌드 분석.

특허 포트폴리오의 IPC·제목/초록·출원인·공동발명자 변화를 함께 보고
"언제 무엇이 달라졌는가"를 후보 신호로 제시한다. 결과는 경쟁사의 실제
조직도나 비공개 프로젝트를 단정하지 않으며, 모든 추론에 원문 레코드 ID를
남긴다.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from typing import Any, Iterable

from .scoring import ipc_subclass, record_subclasses

EN_STOP = {
    "and", "are", "for", "from", "having", "including", "method", "methods",
    "of", "the", "thereof", "this", "using", "with", "apparatus", "device",
    "system", "systems", "manufacturing", "manufacture", "comprising",
}
KO_STOP = {
    "구비", "그것", "대한", "방법", "발명", "이용", "이를", "장치", "제조",
    "포함", "포함하는", "하는", "하기", "위한", "구성", "및", "또는",
}


def _record_id(rec: dict) -> str:
    return str(
        rec.get("application_number")
        or rec.get("publication_number")
        or rec.get("id")
        or rec.get("url")
        or f"{rec.get('application_date', '')}:{rec.get('title', '')}"
    )


def _year(rec: dict) -> int | None:
    raw = rec.get("application_date") or rec.get("publication_date") or rec.get("year")
    match = re.search(r"(?:19|20)\d{2}", str(raw or ""))
    return int(match.group()) if match else None


def _terms(rec: dict) -> set[str]:
    text = f"{rec.get('title', '')} {rec.get('abstract', '')}".lower()
    tokens = re.findall(r"[a-z][a-z0-9+.-]{2,}|[가-힣]{2,}", text)
    return {
        token for token in tokens
        if token not in EN_STOP and token not in KO_STOP and not token.isdigit()
    }


def _distribution(counter: Counter[str]) -> dict[str, float]:
    total = sum(counter.values())
    return {key: value / total for key, value in counter.items()} if total else {}


def _js_divergence(a: Counter[str], b: Counter[str]) -> float:
    """Jensen-Shannon divergence를 0~1로 정규화한다."""
    pa, pb = _distribution(a), _distribution(b)
    keys = set(pa) | set(pb)
    if not keys:
        return 0.0
    score = 0.0
    for key in keys:
        x, y = pa.get(key, 0.0), pb.get(key, 0.0)
        mean = (x + y) / 2
        if x:
            score += 0.5 * x * math.log2(x / mean)
        if y:
            score += 0.5 * y * math.log2(y / mean)
    return max(0.0, min(1.0, score))


def _counter(records: Iterable[dict], field: str) -> Counter[str]:
    out: Counter[str] = Counter()
    for rec in records:
        if field == "ipc":
            out.update(record_subclasses(rec))
        elif field == "terms":
            out.update(_terms(rec))
        elif field == "org":
            value = str(rec.get("applicant") or "미상").strip()
            if value:
                out[value] += 1
        elif field == "team":
            out.update(str(x).strip() for x in rec.get("inventors", []) if str(x).strip())
    return out


def _top(counter: Counter[str], limit: int = 5) -> list[list[Any]]:
    return [[name, count] for name, count in counter.most_common(limit)]


def _evidence(records: Iterable[dict], limit: int = 8) -> list[str]:
    return [_record_id(rec) for rec in list(records)[:limit]]


def _confidence(sample: int, completeness: float) -> str:
    if sample >= 12 and completeness >= 0.75:
        return "높음"
    if sample >= 5 and completeness >= 0.5:
        return "중간"
    return "낮음"


def _quality(records: list[dict]) -> dict[str, Any]:
    total = len(records) or 1
    fields = {
        "date": sum(_year(r) is not None for r in records) / total,
        "ipc": sum(bool(record_subclasses(r)) for r in records) / total,
        "inventors": sum(bool(r.get("inventors")) for r in records) / total,
        "abstract": sum(bool(str(r.get("abstract") or "").strip()) for r in records) / total,
        "applicant": sum(bool(str(r.get("applicant") or "").strip()) for r in records) / total,
    }
    overall = 0.28 * fields["date"] + 0.25 * fields["ipc"] + 0.22 * fields["inventors"]
    overall += 0.15 * fields["applicant"] + 0.10 * fields["abstract"]
    return {
        "overall": round(overall * 100),
        "fields": {key: round(value * 100) for key, value in fields.items()},
        "grade": "A" if overall >= 0.85 else ("B" if overall >= 0.7 else ("C" if overall >= 0.5 else "D")),
    }


def _timeline(records: list[dict]) -> list[dict[str, Any]]:
    grouped: dict[int, list[dict]] = defaultdict(list)
    for rec in records:
        year = _year(rec)
        if year:
            grouped[year].append(rec)

    rows = []
    for year in sorted(grouped):
        batch = grouped[year]
        inventors = {str(x).strip() for r in batch for x in r.get("inventors", []) if str(x).strip()}
        organizations = {str(r.get("applicant") or "").strip() for r in batch if r.get("applicant")}
        rows.append({
            "year": year,
            "patents": len(batch),
            "active_inventors": len(inventors),
            "organizations": len(organizations),
            "top_ipc": _top(_counter(batch, "ipc"), 3),
            "top_terms": _top(_counter(batch, "terms"), 5),
            "evidence_ids": _evidence(batch),
        })
    return rows


def _emerging_topics(records: list[dict], recent_years: int) -> list[dict[str, Any]]:
    years = [_year(r) for r in records]
    years = [y for y in years if y]
    if not years:
        return []
    latest = max(years)
    cutoff = latest - max(1, recent_years) + 1
    recent = [r for r in records if (_year(r) or 0) >= cutoff]
    baseline = [r for r in records if (_year(r) or 9999) < cutoff]
    if not recent:
        return []

    recent_terms, base_terms = _counter(recent, "terms"), _counter(baseline, "terms")
    recent_ipc, base_ipc = _counter(recent, "ipc"), _counter(baseline, "ipc")
    candidates: list[tuple[str, str, int, int]] = []
    candidates.extend((term, "keyword", count, base_terms[term]) for term, count in recent_terms.items())
    candidates.extend((code, "ipc", count, base_ipc[code]) for code, count in recent_ipc.items())

    min_support = 2 if len(records) >= 25 else 1
    scale = len(recent) / max(1, len(baseline))
    output = []
    for topic, kind, now_count, old_count in candidates:
        if now_count < min_support:
            continue
        expected = old_count * scale
        lift = (now_count + 0.5) / (expected + 0.5)
        novelty = now_count / max(1, now_count + old_count)
        if old_count and lift < 1.15:
            continue
        strength = min(100, 18 * math.log2(lift + 1) + 9 * math.sqrt(now_count) + 18 * novelty)
        supporting = [r for r in recent if topic in (_terms(r) if kind == "keyword" else record_subclasses(r))]
        output.append({
            "topic": topic,
            "kind": kind,
            "recent_count": now_count,
            "baseline_count": old_count,
            "lift": round(lift, 2),
            "signal_strength": round(strength),
            "status": "신규" if old_count == 0 else "가속",
            "window": f"{cutoff}–{latest}",
            "evidence_ids": _evidence(supporting, 6),
        })
    output.sort(key=lambda x: (-x["signal_strength"], -x["recent_count"], x["topic"]))
    return output[:12]


def _change_points(records: list[dict], quality: dict, window: int = 3) -> list[dict[str, Any]]:
    years = sorted({_year(r) for r in records if _year(r)})
    if len(years) < 3:
        return []
    candidates = []
    for pivot in years[1:]:
        before = [r for r in records if pivot - window <= (_year(r) or -9999) < pivot]
        after = [r for r in records if pivot <= (_year(r) or 9999) < pivot + window]
        if len(before) < 2 or len(after) < 2:
            continue
        ipc_shift = _js_divergence(_counter(before, "ipc"), _counter(after, "ipc"))
        term_shift = _js_divergence(_counter(before, "terms"), _counter(after, "terms"))
        org_shift = _js_divergence(_counter(before, "org"), _counter(after, "org"))
        team_shift = _js_divergence(_counter(before, "team"), _counter(after, "team"))
        score = round(100 * (0.42 * ipc_shift + 0.23 * term_shift + 0.20 * org_shift + 0.15 * team_shift))
        if score < 18:
            continue
        prior_ipc, next_ipc = _counter(before, "ipc").most_common(1), _counter(after, "ipc").most_common(1)
        prior_org, next_org = _counter(before, "org").most_common(1), _counter(after, "org").most_common(1)
        reasons = []
        if ipc_shift >= 0.25:
            reasons.append("IPC 포트폴리오 변화")
        if term_shift >= 0.25:
            reasons.append("발명 주제어 변화")
        if org_shift >= 0.25:
            reasons.append("출원인 구성 변화")
        if team_shift >= 0.25:
            reasons.append("공동발명자 구성 변화")
        candidates.append({
            "year": pivot,
            "score": score,
            "signals": reasons or ["복합 분포 변화"],
            "from_ipc": prior_ipc[0][0] if prior_ipc else "—",
            "to_ipc": next_ipc[0][0] if next_ipc else "—",
            "from_org": prior_org[0][0] if prior_org else "—",
            "to_org": next_org[0][0] if next_org else "—",
            "sample_before": len(before),
            "sample_after": len(after),
            "confidence": _confidence(min(len(before), len(after)), quality["overall"] / 100),
            "evidence_ids": _evidence(before[-3:] + after[:3]),
        })

    selected = []
    for candidate in sorted(candidates, key=lambda x: -x["score"]):
        if all(abs(candidate["year"] - other["year"]) > 1 for other in selected):
            selected.append(candidate)
        if len(selected) == 4:
            break
    return sorted(selected, key=lambda x: x["year"])


def _eras(records: list[dict], changes: list[dict], quality: dict, target_name: str) -> list[dict[str, Any]]:
    years = [_year(r) for r in records]
    years = [y for y in years if y]
    if not years:
        return []
    first, last = min(years), max(years)
    cuts = sorted(c["year"] for c in changes)
    bounds = [first, *cuts, last + 1]
    eras = []
    for start, stop in zip(bounds, bounds[1:]):
        batch = [r for r in records if start <= (_year(r) or -1) < stop]
        if not batch:
            continue
        colleagues = _counter(batch, "team")
        colleagues.pop(target_name, None)
        eras.append({
            "start_year": start,
            "end_year": stop - 1,
            "patents": len(batch),
            "dominant_ipc": _top(_counter(batch, "ipc"), 4),
            "top_terms": _top(_counter(batch, "terms"), 6),
            "organizations": _top(_counter(batch, "org"), 3),
            "lead_collaborators": _top(colleagues, 5),
            "confidence": _confidence(len(batch), quality["overall"] / 100),
            "evidence_ids": _evidence(batch, 10),
        })
    return eras


def _network(records: list[dict], target_name: str) -> dict[str, Any]:
    node_weight: Counter[tuple[str, str]] = Counter()
    edge_weight: Counter[tuple[str, str, str]] = Counter()
    collaborator_weight: Counter[str] = Counter()

    for rec in records:
        inventors = list(dict.fromkeys(str(x).strip() for x in rec.get("inventors", []) if str(x).strip()))[:12]
        applicant = str(rec.get("applicant") or "").strip()
        for name in inventors:
            node_weight[("inventor", name)] += 1
            if name != target_name:
                collaborator_weight[name] += 1
        if applicant:
            node_weight[("organization", applicant)] += 1
            for name in inventors:
                edge_weight[(f"inv:{name}", f"org:{applicant}", "organization")] += 1
        for i, left in enumerate(inventors):
            for right in inventors[i + 1:]:
                a, b = sorted((left, right))
                edge_weight[(f"inv:{a}", f"inv:{b}", "co_inventor")] += 1

    nodes = [
        {"id": f"{'inv' if kind == 'inventor' else 'org'}:{name}", "label": name,
         "type": kind, "weight": weight, "is_target": kind == "inventor" and name == target_name}
        for (kind, name), weight in node_weight.most_common(80)
    ]
    keep = {node["id"] for node in nodes}
    edges = [
        {"source": source, "target": target, "type": kind, "weight": weight}
        for (source, target, kind), weight in edge_weight.most_common()
        if source in keep and target in keep
    ][:160]
    organizations = []
    for org, count in _counter(records, "org").most_common(12):
        batch = [r for r in records if str(r.get("applicant") or "").strip() == org]
        org_years = [_year(r) for r in batch if _year(r)]
        organizations.append({
            "organization": org,
            "patents": count,
            "from_year": min(org_years) if org_years else None,
            "to_year": max(org_years) if org_years else None,
            "top_ipc": _top(_counter(batch, "ipc"), 3),
            "evidence_ids": _evidence(batch, 5),
        })
    return {
        "nodes": nodes,
        "edges": edges,
        "top_collaborators": _top(collaborator_weight, 15),
        "organizations": organizations,
    }


def build(records: list[dict], target_name: str = "", recent_years: int = 3) -> dict[str, Any]:
    """정규화된 특허 레코드 목록을 기술 인텔리전스로 변환한다."""
    clean = [r for r in records if isinstance(r, dict)]
    quality = _quality(clean)
    timeline = _timeline(clean)
    changes = _change_points(clean, quality)
    emerging = _emerging_topics(clean, recent_years)
    eras = _eras(clean, changes, quality, target_name)
    network = _network(clean, target_name)

    years = [row["year"] for row in timeline]
    summary = []
    if eras:
        latest = eras[-1]
        ipc = latest["dominant_ipc"][0][0] if latest["dominant_ipc"] else "분류 미상"
        terms = ", ".join(x[0] for x in latest["top_terms"][:3]) or "주제어 부족"
        summary.append(f"최근 구간({latest['start_year']}–{latest['end_year']})의 중심은 {ipc}, 핵심 주제어는 {terms}입니다.")
    if changes:
        strongest = max(changes, key=lambda x: x["score"])
        summary.append(f"가장 큰 포트폴리오 변화 후보는 {strongest['year']}년(신호 {strongest['score']}/100)입니다.")
    if emerging:
        summary.append("최근 상승 신호: " + ", ".join(item["topic"] for item in emerging[:4]) + ".")
    if not summary:
        summary.append("변화 추론에 필요한 연도·IPC 데이터가 충분하지 않습니다.")

    return {
        "scope": {
            "records": len(clean),
            "from_year": min(years) if years else None,
            "to_year": max(years) if years else None,
            "recent_years": max(1, recent_years),
            "target_name": target_name,
        },
        "executive_summary": summary,
        "data_quality": quality,
        "timeline": timeline,
        "technology_eras": eras,
        "change_points": changes,
        "emerging_topics": emerging,
        "network": network,
        "methodology": {
            "change_detection": "3년 전후 창의 IPC 42%·주제어 23%·출원인 20%·팀 15% Jensen-Shannon divergence",
            "emerging_signal": "최근 창의 문서 빈도를 과거 창과 문서 수 기준으로 정규화한 lift·신규성·지지 건수",
            "evidence_policy": "각 신호는 application/publication ID를 보존하며 비공개 프로젝트·조직을 단정하지 않음",
            "limitation": "상승 신호는 대상 포트폴리오 내부 기준이며 시장 전체 신규성 또는 특허 가치 평가가 아님",
            "publication_lag": "최근 약 18개월은 미공개 출원이 남아 활동량이 과소 집계될 수 있음",
        },
    }
