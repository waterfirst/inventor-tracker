"""3층 동명이인 판별.

Layer 1  소속 이력 (기간 포함)      +3
Layer 2  공동발명자 네트워크        +4 / +2
Layer 3  IPC 기술 프로파일          +2 / +1 / -2
보조     연구 키워드                +1 (최대 +2)

핵심은 Layer 2다. 소속은 바뀌어도 같이 일한 동료는 따라간다.
"""
from __future__ import annotations

from collections import Counter
from typing import Any

from .settings import Profile

W_AFFILIATION = 3
W_COINVENTOR_STRONG = 4  # 2명 이상 겹침
W_COINVENTOR_WEAK = 2  # 1명 겹침
W_IPC_TOP3 = 2
W_IPC_TOP10 = 1
W_IPC_UNRELATED = -2
W_KEYWORD = 1
KEYWORD_CAP = 2


def ipc_subclass(code: str) -> str:
    """'H10K59/122' -> 'H10K' (IPC 서브클래스 4자리)."""
    return (code or "").strip().upper()[:4]


def record_subclasses(rec: dict) -> set[str]:
    return {ipc_subclass(c) for c in rec.get("ipc_codes", []) if c}


# --------------------------------------------------------------------------
# Layer 1 — 소속 이력
# --------------------------------------------------------------------------
def score_affiliation(rec: dict, profile: Profile) -> tuple[int, str]:
    """모든 소속을 평가해 가장 높은 점수를 취한다.

    조기 return 하면 안 된다. 소속명이 부분 문자열로 겹칠 때
    (예: 삼성전자 / 삼성디스플레이) 먼저 걸린 쪽의 기간 불일치 때문에
    실제로 맞는 소속을 놓치게 된다.
    """
    applicant = rec.get("applicant", "")
    when = rec.get("application_date_obj")

    best_score, best_why = 0, ""
    for aff in profile.affiliations:
        if not aff.matches_applicant(applicant):
            continue
        if aff.covers(when):
            tag = "권리승계" if aff.inherited else "재직기간"
            score, why = W_AFFILIATION, f"소속 일치({aff.org}, {tag})"
        else:
            score, why = 1, f"소속명 일치하나 기간 불일치({aff.org})"
        if score > best_score:
            best_score, best_why = score, why
    return best_score, best_why


# --------------------------------------------------------------------------
# Layer 2 — 공동발명자 네트워크
# --------------------------------------------------------------------------
def build_seed_colleagues(
    records: list[dict], profile: Profile
) -> Counter[str]:
    """확실한 본인 특허에서 동료 집합을 만든다.

    시드 선정 우선순위:
      1) config 의 seed_applications
      2) 없으면 '소속 이력 + 기간'이 정확히 일치하는 건
    """
    self_names = {profile.name_ko, profile.name_en} - {""}
    seeds: list[dict] = []

    if profile.seed_applications:
        want = {s.replace("-", "") for s in profile.seed_applications}
        seeds = [
            r for r in records
            if r.get("application_number", "").replace("-", "") in want
        ]

    if not seeds:
        seeds = [r for r in records if score_affiliation(r, profile)[0] >= W_AFFILIATION]

    colleagues: Counter[str] = Counter()
    for rec in seeds:
        for name in rec.get("inventors", []):
            if name not in self_names:
                colleagues[name] += 1
    return colleagues


def score_coinventors(
    rec: dict, colleagues: Counter[str], profile: Profile
) -> tuple[int, str]:
    if not colleagues:
        return 0, ""
    self_names = {profile.name_ko, profile.name_en} - {""}
    overlap = [n for n in rec.get("inventors", []) if n in colleagues and n not in self_names]

    if len(overlap) >= 2:
        return W_COINVENTOR_STRONG, f"공동발명자 {len(overlap)}명 일치({', '.join(overlap[:3])})"
    if len(overlap) == 1:
        return W_COINVENTOR_WEAK, f"공동발명자 1명 일치({overlap[0]})"
    return 0, ""


def propagate(
    records: list[dict], profile: Profile, max_rounds: int = 3
) -> Counter[str]:
    """확정된 특허의 공동발명자를 동료 집합에 계속 추가하며 수렴시킨다."""
    colleagues = build_seed_colleagues(records, profile)
    self_names = {profile.name_ko, profile.name_en} - {""}

    for _ in range(max_rounds):
        added = 0
        for rec in records:
            base = score_affiliation(rec, profile)[0]
            co = score_coinventors(rec, colleagues, profile)[0]
            ipc = score_ipc(rec, profile)[0]
            if base + co + ipc >= profile.match_threshold:
                for name in rec.get("inventors", []):
                    if name not in self_names and name not in colleagues:
                        colleagues[name] += 1
                        added += 1
        if added == 0:
            break
    return colleagues


# --------------------------------------------------------------------------
# Layer 3 — IPC 기술 프로파일
# --------------------------------------------------------------------------
def score_ipc(rec: dict, profile: Profile) -> tuple[int, str]:
    subs = record_subclasses(rec)
    if not subs:
        return 0, ""

    excluded = subs & {s.upper() for s in profile.ipc_exclude}
    if excluded:
        return W_IPC_UNRELATED, f"제외 IPC({', '.join(sorted(excluded))})"

    if not profile.ipc_profile:
        return 0, ""

    top3 = {s.upper() for s in profile.ipc_profile[:3]}
    top10 = {s.upper() for s in profile.ipc_profile[:10]}

    hit3 = subs & top3
    if hit3:
        return W_IPC_TOP3, f"IPC 주력 분야({', '.join(sorted(hit3))})"
    hit10 = subs & top10
    if hit10:
        return W_IPC_TOP10, f"IPC 인접 분야({', '.join(sorted(hit10))})"
    return W_IPC_UNRELATED, f"IPC 프로파일 무관({', '.join(sorted(subs)[:3])})"


# --------------------------------------------------------------------------
# 보조 — 키워드
# --------------------------------------------------------------------------
def score_keywords(rec: dict, profile: Profile) -> tuple[int, str]:
    if not profile.keywords:
        return 0, ""
    blob = f"{rec.get('title', '')} {rec.get('abstract', '')}".lower()
    hits = [k for k in profile.keywords if k and k.lower() in blob]
    if not hits:
        return 0, ""
    return min(len(hits) * W_KEYWORD, KEYWORD_CAP), f"키워드({', '.join(hits[:3])})"


# --------------------------------------------------------------------------
# 통합
# --------------------------------------------------------------------------
def classify(records: list[dict], profile: Profile) -> dict[str, Any]:
    """전체 레코드를 확정 / 확인필요 / 배제로 나눈다."""
    colleagues = propagate(records, profile)

    confirmed, review, rejected = [], [], []

    for rec in records:
        parts, reasons = [], []
        for fn in (score_affiliation, score_keywords):
            pts, why = fn(rec, profile)
            parts.append(pts)
            if why:
                reasons.append(f"{why} {pts:+d}")

        pts, why = score_coinventors(rec, colleagues, profile)
        parts.append(pts)
        if why:
            reasons.append(f"{why} {pts:+d}")

        pts, why = score_ipc(rec, profile)
        parts.append(pts)
        if why:
            reasons.append(f"{why} {pts:+d}")

        total = sum(parts)
        rec = {**rec, "_score": total, "_reasons": reasons}

        if total >= profile.match_threshold:
            confirmed.append(rec)
        elif total >= profile.review_threshold:
            review.append(rec)
        else:
            rejected.append(rec)

    for bucket in (confirmed, review, rejected):
        bucket.sort(key=lambda r: (-r["_score"], r.get("application_date", "")))

    return {
        "confirmed": confirmed,
        "review": review,
        "rejected": rejected,
        "colleagues": colleagues.most_common(20),
        "threshold": profile.match_threshold,
    }


def summarize(records: list[dict]) -> dict[str, Any]:
    """출원인 / IPC / 연도 / 상태 분포."""
    applicants = Counter(r.get("applicant", "미상") for r in records)
    status = Counter(r.get("register_status", "미상") for r in records)
    years = Counter(
        (r.get("application_date") or "")[:4] for r in records if r.get("application_date")
    )
    ipc = Counter()
    for r in records:
        for s in record_subclasses(r):
            ipc[s] += 1

    return {
        "applicants": applicants.most_common(15),
        "status": status.most_common(),
        "years": sorted(years.items()),
        "ipc": ipc.most_common(15),
        "total": len(records),
    }
