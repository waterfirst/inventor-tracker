"""Google Scholar 조회.

핵심 개선 두 가지:
  1) scholar_id 를 알면 프로필 페이지를 직접 파싱한다 (scholarly 차단 회피)
  2) US Patent 를 논문에서 분리한다 — 이걸 안 하면 논문 수가 10배 부풀려진다
"""
from __future__ import annotations

import re
from typing import Any

import requests
from bs4 import BeautifulSoup

PROFILE_URL = "https://scholar.google.com/citations"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0 Safari/537.36"
    ),
    "Accept-Language": "ko,en;q=0.8",
}
TIMEOUT = 30

PATENT_HINTS = ("us patent", "patent app", "특허", "patents.google.com")


def is_patent(venue: str, url: str = "") -> bool:
    blob = f"{venue} {url}".lower()
    return any(h in blob for h in PATENT_HINTS)


def fetch_profile(scholar_id: str, max_results: int = 200) -> dict[str, Any]:
    """프로필 ID로 지표 + 문헌 목록을 가져온다."""
    if not scholar_id:
        return {"metrics": {}, "papers": [], "patents": [], "error": "scholar_id 없음"}

    params = {
        "hl": "ko",
        "user": scholar_id,
        "view_op": "list_works",
        "sortby": "pubdate",
        "pagesize": min(max_results, 100),
    }
    try:
        resp = requests.get(PROFILE_URL, params=params, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
    except requests.RequestException as exc:
        return {"metrics": {}, "papers": [], "patents": [], "error": f"Scholar 요청 실패: {exc}"}

    soup = BeautifulSoup(resp.text, "html.parser")

    # 지표 테이블 (인용 / h-index / i10)
    metrics: dict[str, Any] = {}
    cells = [td.get_text(strip=True) for td in soup.select("#gsc_rsb_st td")]
    labels = ["citations", "h_index", "i10_index"]
    for i, label in enumerate(labels):
        base = i * 3
        if base + 2 < len(cells):
            metrics[label] = cells[base + 1]
            metrics[f"{label}_recent"] = cells[base + 2]

    papers: list[dict] = []
    patents: list[dict] = []

    for row in soup.select("#gsc_a_b .gsc_a_tr"):
        a = row.select_one(".gsc_a_at")
        if not a:
            continue
        title = a.get_text(strip=True)
        link = "https://scholar.google.com" + a.get("href", "")
        greys = row.select(".gs_gray")
        authors = greys[0].get_text(strip=True) if greys else ""
        venue = greys[1].get_text(strip=True) if len(greys) > 1 else ""
        cited = row.select_one(".gsc_a_ac")
        year = row.select_one(".gsc_a_h")

        item = {
            "title": title,
            "authors": authors,
            "venue": venue,
            "year": year.get_text(strip=True) if year else "",
            "citations": int(cited.get_text(strip=True) or 0) if cited else 0,
            "url": link,
        }
        (patents if is_patent(venue, link) else papers).append(item)

    return {
        "metrics": metrics,
        "papers": papers,
        "patents": patents,
        "error": "",
    }


def search_profile_id(name_en: str, affiliation: str = "") -> list[dict[str, str]]:
    """이름으로 저자 프로필 후보를 찾는다 (ID를 모를 때)."""
    query = f"{name_en} {affiliation}".strip()
    params = {"hl": "ko", "view_op": "search_authors", "mauthors": query}
    try:
        resp = requests.get(PROFILE_URL, params=params, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
    except requests.RequestException:
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    out = []
    for card in soup.select(".gsc_1usr"):
        a = card.select_one(".gs_ai_name a")
        if not a:
            continue
        href = a.get("href", "")
        m = re.search(r"user=([\w-]+)", href)
        aff = card.select_one(".gs_ai_aff")
        cited = card.select_one(".gs_ai_cby")
        out.append({
            "scholar_id": m.group(1) if m else "",
            "name": a.get_text(strip=True),
            "affiliation": aff.get_text(strip=True) if aff else "",
            "cited_by": cited.get_text(strip=True) if cited else "",
        })
    return out
