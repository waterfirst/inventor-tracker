"""OpenAlex 공식 REST API 기반 학술 포트폴리오 수집기."""
from __future__ import annotations

import os
import re
from typing import Any

import requests

BASE_URL = "https://api.openalex.org"
TIMEOUT = 30


def _params(extra: dict[str, Any] | None = None) -> dict[str, Any]:
    params = dict(extra or {})
    api_key = os.environ.get("OPENALEX_API_KEY", "").strip()
    email = os.environ.get("OPENALEX_CONTACT_EMAIL", "").strip()
    if api_key:
        params["api_key"] = api_key
    if email:
        params["mailto"] = email
    return params


def _get(path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    headers = {"User-Agent": "InventorTracker/2.0 (technology intelligence)"}
    response = requests.get(
        f"{BASE_URL}/{path.lstrip('/')}", params=_params(params), headers=headers, timeout=TIMEOUT
    )
    response.raise_for_status()
    return response.json()


def _id(value: str) -> str:
    return str(value or "").rstrip("/").split("/")[-1]


def _abstract(inverted: dict[str, list[int]] | None) -> str:
    if not inverted:
        return ""
    positioned = [(position, word) for word, positions in inverted.items() for position in positions]
    return " ".join(word for _, word in sorted(positioned))


def search_authors(name: str, affiliation: str = "", limit: int = 8) -> list[dict[str, Any]]:
    """이름으로 동명이인 후보를 찾고 소속·ORCID·works 수를 함께 반환한다."""
    query = name.strip()
    if not query:
        return []
    try:
        payload = _get("authors", {
            "search": query,
            "per-page": min(max(limit * 4, 12), 50),
            "select": "id,display_name,orcid,works_count,cited_by_count,last_known_institutions",
        })
    except requests.RequestException:
        return []
    output = []
    normalized_name = "".join(query.lower().replace("‐", "-").split())
    name_tokens = set(re.findall(r"[a-z가-힣]+", query.lower()))
    normalized_aff = "".join(affiliation.lower().split())
    for author in payload.get("results", []):
        institutions = author.get("last_known_institutions") or []
        display_name = author.get("display_name", "")
        aff_names = [x.get("display_name", "") for x in institutions if x.get("display_name")]
        candidate_name = "".join(display_name.lower().replace("‐", "-").split())
        exact = candidate_name == normalized_name
        candidate_tokens = set(re.findall(r"[a-z가-힣]+", display_name.lower()))
        name_overlap = len(name_tokens & candidate_tokens)
        affiliation_hit = bool(normalized_aff) and any(
            normalized_aff in "".join(value.lower().split()) or "".join(value.lower().split()) in normalized_aff
            for value in aff_names
        )
        output.append({
            "openalex_id": _id(author.get("id", "")),
            "name": display_name,
            "orcid": author.get("orcid", ""),
            "works_count": author.get("works_count", 0),
            "cited_by_count": author.get("cited_by_count", 0),
            "affiliations": aff_names,
            "match_score": (100 if exact else 0) + (25 if affiliation_hit else 0) + name_overlap,
        })
    output.sort(key=lambda x: (-x["match_score"], -x["works_count"], x["name"]))
    return output[:limit]


def fetch_author(author_id: str, max_results: int = 200) -> dict[str, Any]:
    """저자 지표와 works를 최대 max_results건까지 가져온다."""
    clean_id = _id(author_id)
    if not clean_id:
        return {"metrics": {}, "papers": [], "error": "openalex_id 없음", "source": "OpenAlex"}
    try:
        author = _get(f"authors/{clean_id}")
        papers: list[dict[str, Any]] = []
        cursor = "*"
        while len(papers) < max_results and cursor:
            payload = _get("works", {
                "filter": f"author.id:{clean_id}",
                "sort": "publication_date:desc",
                "per-page": min(100, max_results - len(papers)),
                "cursor": cursor,
                "select": (
                    "id,doi,display_name,publication_year,publication_date,cited_by_count,"
                    "primary_location,authorships,primary_topic,topics,keywords,abstract_inverted_index,type"
                ),
            })
            for work in payload.get("results", []):
                location = work.get("primary_location") or {}
                source = location.get("source") or {}
                authorships = work.get("authorships") or []
                topics = work.get("topics") or []
                papers.append({
                    "id": _id(work.get("id", "")),
                    "doi": work.get("doi", ""),
                    "title": work.get("display_name", ""),
                    "authors": ", ".join(
                        (x.get("author") or {}).get("display_name", "") for x in authorships
                        if (x.get("author") or {}).get("display_name")
                    ),
                    "institutions": list(dict.fromkeys(
                        inst.get("display_name", "") for x in authorships for inst in (x.get("institutions") or [])
                        if inst.get("display_name")
                    )),
                    "venue": source.get("display_name", ""),
                    "year": work.get("publication_year", ""),
                    "publication_date": work.get("publication_date", ""),
                    "citations": work.get("cited_by_count", 0),
                    "type": work.get("type", ""),
                    "primary_topic": (work.get("primary_topic") or {}).get("display_name", ""),
                    "topics": [x.get("display_name", "") for x in topics if x.get("display_name")],
                    "abstract": _abstract(work.get("abstract_inverted_index")),
                    "url": work.get("doi") or work.get("id", ""),
                })
            next_cursor = (payload.get("meta") or {}).get("next_cursor")
            if not payload.get("results") or next_cursor == cursor:
                break
            cursor = next_cursor
    except (requests.RequestException, ValueError) as exc:
        return {"metrics": {}, "papers": [], "error": f"OpenAlex 요청 실패: {exc}", "source": "OpenAlex"}

    summary = author.get("summary_stats") or {}
    return {
        "source": "OpenAlex",
        "author": {
            "id": clean_id,
            "name": author.get("display_name", ""),
            "orcid": author.get("orcid", ""),
            "institutions": [
                (x.get("institution") or {}).get("display_name", "")
                for x in author.get("affiliations", []) if (x.get("institution") or {}).get("display_name")
            ],
        },
        "metrics": {
            "citations": author.get("cited_by_count", 0),
            "works_count": author.get("works_count", 0),
            "h_index": summary.get("h_index", ""),
            "i10_index": summary.get("i10_index", ""),
            "two_year_mean_citedness": summary.get("2yr_mean_citedness", ""),
        },
        "papers": papers,
        "error": "",
    }
