"""KIPRIS·EPO·USPTO·Lens 계열 내보내기를 공통 특허 스키마로 정규화한다."""
from __future__ import annotations

import re
from typing import Any


ALIASES = {
    "title": ("title", "invention_title", "발명의명칭", "발명명칭"),
    "abstract": ("abstract", "summary", "초록", "요약"),
    "applicant": ("applicant", "assignee", "owner", "출원인", "권리자"),
    "inventors": ("inventors", "inventor", "발명자"),
    "application_number": ("application_number", "application_no", "applno", "출원번호"),
    "publication_number": ("publication_number", "publication_no", "pubno", "공개번호"),
    "application_date": ("application_date", "filing_date", "priority_date", "출원일", "우선일"),
    "ipc_codes": ("ipc_codes", "ipc", "cpc", "classifications", "IPC"),
    "register_status": ("register_status", "legal_status", "status", "등록상태", "법적상태"),
    "url": ("url", "link", "document_url", "원문링크"),
    "source": ("source", "database", "출처"),
}


def _pick(row: dict, names: tuple[str, ...]) -> Any:
    def normalized(value: Any) -> str:
        return re.sub(r"[^0-9a-z가-힣]", "", str(value).strip().lower())

    lower = {normalized(key): value for key, value in row.items()}
    for name in names:
        if name in row and row[name] not in (None, ""):
            return row[name]
        value = lower.get(normalized(name))
        if value not in (None, ""):
            return value
    return ""


def _list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    if isinstance(value, dict):
        return [str(x).strip() for x in value.values() if str(x).strip()]
    return [x.strip() for x in re.split(r"[;,|\n]", str(value or "")) if x.strip()]


def _date(value: Any) -> str:
    match = re.search(r"((?:19|20)\d{2})[-./]?(\d{2})?[-./]?(\d{2})?", str(value or ""))
    if not match:
        return str(value or "").strip()
    year, month, day = match.groups()
    return year + (month or "") + (day or "")


def normalize_record(row: dict[str, Any], default_source: str = "import") -> dict[str, Any]:
    out = {field: _pick(row, aliases) for field, aliases in ALIASES.items()}
    out["inventors"] = _list(out["inventors"])
    out["ipc_codes"] = _list(out["ipc_codes"])
    out["application_date"] = _date(out["application_date"])
    out["source"] = str(out["source"] or default_source)
    out["title"] = str(out["title"] or "(제목 없음)")
    return out


def normalize_records(rows: list[dict[str, Any]], default_source: str = "import") -> list[dict[str, Any]]:
    return [normalize_record(row, default_source) for row in rows if isinstance(row, dict)]
