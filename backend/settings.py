"""설정/프로필 로딩 — config.yaml + API 키 파일을 읽어 구조화한다."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent


# --------------------------------------------------------------------------
# API 키 로딩 — 키는 파일에만 두고 코드/로그/응답에 절대 노출하지 않는다.
# --------------------------------------------------------------------------
def _extract_key(text: str) -> str:
    """`KIPRIS_SERVICE_KEY=xxx` 또는 `kipris = xxx` 형식에서 키를 뽑는다."""
    for pattern in (
        r"KIPRIS_SERVICE_KEY\s*=\s*(\S+)",
        r"KIPRIS_KEY\s*=\s*(\S+)",
        r"kipris\s*=\s*(\S+)",
    ):
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            return m.group(1).strip().strip("\"'")
    return ""


def load_kipris_key(key_file: str | None) -> str:
    """KIPRIS 서비스키를 읽는다.

    우선순위:
      1) 환경변수 KIPRIS_SERVICE_KEY
      2) 프로젝트 루트의 .env
      3) config.yaml 의 kipris.key_file
    키 값은 어떤 경로로도 로그/응답에 출력하지 않는다.
    """
    import os

    env_key = os.environ.get("KIPRIS_SERVICE_KEY", "").strip()
    if env_key:
        return env_key

    dotenv = ROOT / ".env"
    if dotenv.exists():
        key = _extract_key(dotenv.read_text(encoding="utf-8", errors="replace"))
        if key:
            return key

    if not key_file:
        return ""
    p = Path(key_file)
    if not p.is_absolute():
        p = ROOT / p
    if not p.exists():
        return ""
    return _extract_key(p.read_text(encoding="utf-8", errors="replace"))


# --------------------------------------------------------------------------
# 프로필 모델
# --------------------------------------------------------------------------
@dataclass
class Affiliation:
    """소속 1건. 기간이 붙는다 — 사람은 이직/분사/매각으로 소속이 바뀐다."""

    org: str
    aliases: list[str] = field(default_factory=list)
    date_from: date | None = None
    date_to: date | None = None
    inherited: bool = False  # 재직이 아니라 사업 양수로 권리가 넘어간 경우

    def names(self) -> list[str]:
        return [self.org, *self.aliases]

    def covers(self, when: date | None) -> bool:
        """출원일이 이 소속의 유효 기간에 들어가는지."""
        if self.inherited:
            return True  # 권리 승계는 기간 무관
        if when is None:
            return True
        if self.date_from and when < self.date_from:
            return False
        if self.date_to and when > self.date_to:
            return False
        return True

    def matches_applicant(self, applicant: str) -> bool:
        if not applicant:
            return False
        low = applicant.replace(" ", "").lower()
        return any(n.replace(" ", "").lower() in low for n in self.names() if n)


@dataclass
class Profile:
    name_ko: str
    name_en: str = ""
    scholar_id: str = ""
    openalex_id: str = ""
    affiliations: list[Affiliation] = field(default_factory=list)
    ipc_profile: list[str] = field(default_factory=list)
    ipc_exclude: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    seed_applications: list[str] = field(default_factory=list)
    match_threshold: int = 5
    review_threshold: int = 2

    @property
    def display_name(self) -> str:
        return self.name_ko or self.name_en


def _parse_date(v: Any) -> date | None:
    if v in (None, "", "null"):
        return None
    if isinstance(v, date):
        return v
    s = str(v).strip()
    for fmt in ("%Y-%m-%d", "%Y-%m", "%Y"):
        try:
            from datetime import datetime

            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _as_list(v: Any) -> list[str]:
    """문자열이 들어와도 글자 단위로 쪼개지지 않게 방어한다."""
    if v is None:
        return []
    if isinstance(v, str):
        s = v.strip().strip("[]")
        return [x.strip().strip("\"'") for x in s.split(",") if x.strip()]
    return [str(x) for x in v]


def _parse_affiliation(d: dict) -> Affiliation:
    return Affiliation(
        org=str(d.get("org", "")).strip(),
        aliases=_as_list(d.get("aliases")),
        date_from=_parse_date(d.get("from")),
        date_to=_parse_date(d.get("to")),
        inherited=bool(d.get("inherited", False)),
    )


def parse_profile(d: dict) -> Profile:
    return Profile(
        name_ko=str(d.get("name_ko", "")).strip(),
        name_en=str(d.get("name_en", "")).strip(),
        scholar_id=str(d.get("scholar_id", "")).strip(),
        openalex_id=str(d.get("openalex_id", "")).strip(),
        affiliations=[_parse_affiliation(a) for a in (d.get("affiliation_history") or [])],
        ipc_profile=[i.upper() for i in _as_list(d.get("ipc_profile"))],
        ipc_exclude=[i.upper() for i in _as_list(d.get("ipc_exclude"))],
        keywords=_as_list(d.get("keywords")),
        seed_applications=_as_list(d.get("seed_applications")),
        match_threshold=int(d.get("match_threshold", 5)),
        review_threshold=int(d.get("review_threshold", 2)),
    )


@dataclass
class AppConfig:
    profiles: list[Profile]
    kipris_key: str
    kipris_max_results: int = 300
    scholar_max_results: int = 200
    openalex_max_results: int = 200
    raw: dict = field(default_factory=dict)


def load_config(path: str | Path = None) -> AppConfig:
    p = Path(path) if path else ROOT / "config.yaml"
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}

    profiles = [parse_profile(x) for x in (data.get("profiles") or [])]
    kipris_cfg = data.get("kipris") or {}

    return AppConfig(
        profiles=profiles,
        kipris_key=load_kipris_key(kipris_cfg.get("key_file")),
        kipris_max_results=int(kipris_cfg.get("max_results", 300)),
        scholar_max_results=int((data.get("scholar") or {}).get("max_results", 200)),
        openalex_max_results=int((data.get("openalex") or {}).get("max_results", 200)),
        raw=data,
    )
