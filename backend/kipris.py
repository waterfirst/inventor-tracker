"""KIPRIS 특허 조회.

두 경로를 지원한다.
  1) Plus OpenAPI (서비스키 필요) — 기본
  2) 웹 검색식 백업 경로 — API가 발명자 필드를 안 주거나 키가 없을 때 참고용

중요: 웹 검색식에서 발명자 연산자는 IN=[이름] 이다. IV= 는 무효(0건)다.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import date, datetime
from typing import Any

import requests

HOST = "http://plus.kipris.or.kr"

# KIPRIS Plus는 API 경로를 개편했다(/openapi/rest → /kipo-api/kipi).
# 인증 파라미터명도 ServiceKey → accessKey 로 바뀌었다.
# 계정/발급 시점에 따라 동작하는 조합이 다르므로 순서대로 시도한다.
# 검증된 서비스명은 patUtiModInfoSearchSevice 다 (patUtili... 아님).
# 인증 파라미터는 ServiceKey, 발명자 필드는 inventor(단수).
# 잘못된 서비스명으로 호출하면 [31] DEADLINE_HAS_EXPIRED 가 반환되므로
# 키 만료로 오인하기 쉽다.
SERVICE = "patUtiModInfoSearchSevice"

# KIPRIS 마이페이지가 발급하는 값의 이름이 "REST AccessKey" 이므로 accessKey 가 1순위다.
ENDPOINTS: list[tuple[str, str]] = [
    (f"{HOST}/kipo-api/kipi/{SERVICE}/getAdvancedSearch", "accessKey"),
    (f"{HOST}/kipo-api/kipi/{SERVICE}/getAdvancedSearch", "ServiceKey"),
    (f"{HOST}/openapi/rest/{SERVICE}/getAdvancedSearch", "accessKey"),
    (f"{HOST}/openapi/rest/{SERVICE}/freeSearchInfo", "accessKey"),
]
DETAIL_ENDPOINTS: list[str] = [
    f"{HOST}/kipo-api/kipi/{SERVICE}/getBibliographyDetailInfoSearch",
    f"{HOST}/openapi/rest/{SERVICE}/getBibliographyDetailInfoSearch",
]

# 발명자 검색 파라미터명 (단수가 정답)
INVENTOR_PARAMS = ["inventor", "inventors"]

# API가 요구하는 전체 파라미터 세트. 일부만 보내면 [10] 이 난다.
PARAM_SETS: list[tuple[str, dict]] = [
    # 검증된 호출과 동일 (빈 값은 _try_once 에서 자동 제거)
    ("표준", {
        "patent": "true",
        "utility": "true",
        "sortSpec": "AD",
        "descSort": "true",
        "numOfRows": 20,
        "pageNo": 1,
    }),
    ("정렬제외", {
        "patent": "true",
        "utility": "true",
        "numOfRows": 20,
        "pageNo": 1,
    }),
    ("페이징만", {"numOfRows": 20, "pageNo": 1}),
    ("검색어만", {}),
]

TIMEOUT = 30

# 한 번 성공한 (url, key_param, inventor_param, page_style) 조합을 기억한다.
_working: tuple[str, str, str, str] | None = None


def _text(node: ET.Element, *tags: str) -> str:
    """여러 후보 태그 중 먼저 값이 있는 것을 돌려준다 (스펙 변동 대비)."""
    for tag in tags:
        el = node.find(tag)
        if el is not None and el.text:
            return el.text.strip()
    return ""


def _parse_date(s: str) -> date | None:
    s = (s or "").replace("-", "").replace(".", "").strip()
    if len(s) != 8 or not s.isdigit():
        return None
    try:
        return datetime.strptime(s, "%Y%m%d").date()
    except ValueError:
        return None


def _split_names(raw: str) -> list[str]:
    """'홍길동|김철수' / '홍길동, 김철수' 등 구분자를 통일해 분리한다."""
    if not raw:
        return []
    for sep in ("|", ";", ",", "·"):
        raw = raw.replace(sep, "")
    return [x.strip() for x in raw.split("") if x.strip()]


def _kipris_url(app_no: str) -> str:
    an = (app_no or "").replace("-", "")
    if not an:
        return ""
    return f"https://www.kipris.or.kr/khome/search/searchResult.do?applicationNumber={an}"


def normalize(item: ET.Element) -> dict[str, Any]:
    """KIPRIS item -> 표준 dict.

    실제 응답 필드는 PascalCase다 (InventionName, Applicant, RegistrationStatus…).
    스펙/서비스별 편차가 있어 후보를 여러 개 둔다.
    """
    app_no = _text(item, "ApplicationNumber", "applicationNumber")
    app_date = _text(item, "ApplicationDate", "applicationDate")
    inventors_raw = _text(item, "InventorName", "inventorName", "Inventor", "inventors")
    ipc_raw = _text(
        item,
        "InternationalpatentclassificationNumber",
        "InternationalPatentClassificationNumber",
        "ipcNumber",
        "IpcNumber",
    )

    return {
        "source": "kipris",
        "title": _text(item, "InventionName", "inventionName", "inventionTitle"),
        "applicant": _text(item, "Applicant", "applicantName", "ApplicantName"),
        "inventors": _split_names(inventors_raw),
        "application_number": app_no,
        "application_date": app_date,
        "application_date_obj": _parse_date(app_date),
        "register_status": _text(item, "RegistrationStatus", "registerStatus"),
        "register_number": _text(item, "RegistrationNumber", "registerNumber"),
        "ipc": ipc_raw,
        "ipc_codes": [c.strip() for c in ipc_raw.replace("|", " ").split() if c.strip()],
        "abstract": _text(item, "Abstract", "astrtCont", "abstractContent"),
        "url": _kipris_url(app_no),
    }


def _try_once(url: str, key_param: str, key: str, params: dict) -> ET.Element:
    """엔드포인트 1개를 호출한다. 실패 사유를 명확한 예외로 올린다.

    빈 값 파라미터는 반드시 제거한다. KIPRIS는 `lastvalue=` 처럼 값이 빈
    파라미터가 오면 [10] INVALID_REQUEST_PARAMETER 로 거절한다.
    """
    q = {k: v for k, v in params.items() if v not in (None, "")}
    q[key_param] = key
    resp = requests.get(url, params=q, timeout=TIMEOUT, allow_redirects=True)

    # KIPRIS는 잘못된 요청을 code400.jsp 같은 HTML 안내페이지로 넘긴다.
    final = str(resp.url)
    ctype = resp.headers.get("Content-Type", "")
    if "code400" in final or "code500" in final or "html" in ctype.lower():
        raise RuntimeError(f"HTML 안내페이지 반환({final.rsplit('/', 1)[-1]})")

    resp.raise_for_status()

    try:
        root = ET.fromstring(resp.content)
    except ET.ParseError as exc:
        raise RuntimeError(f"XML 파싱 실패: {exc}") from exc

    code = root.findtext(".//resultCode")
    if code and code not in ("00", "0"):
        msg = root.findtext(".//resultMsg") or "unknown"
        raise RuntimeError(f"API 오류[{code}] {msg}")
    return root


def _combos() -> list[tuple[str, str, str, str]]:
    """(엔드포인트, 인증, 발명자필드, 페이징세트명) 조합. 성공 이력을 우선한다."""
    all_combos = [
        (url, kp, ip, ps_name)
        for url, kp in ENDPOINTS
        for ip in INVENTOR_PARAMS
        for ps_name, _ in PARAM_SETS
    ]
    if _working:
        return [_working] + [c for c in all_combos if c != _working]
    return all_combos


def _page_params(ps_name: str, start: int, count: int) -> dict:
    """페이징 세트명을 실제 파라미터로 바꾼다."""
    base = dict(next(p for n, p in PARAM_SETS if n == ps_name))
    if "numOfRows" in base:
        base.update(numOfRows=count, pageNo=(start - 1) // max(count, 1) + 1)
    return base


def _request(name: str, key: str, start: int = 1, count: int = 100) -> ET.Element:
    """동작하는 조합을 찾아 호출한다."""
    global _working

    errors: list[str] = []
    seen: set[str] = set()

    for url, key_param, inv_param, ps_name in _combos():
        params = {**_page_params(ps_name, start, count), inv_param: name}
        try:
            root = _try_once(url, key_param, key, params)
            _working = (url, key_param, inv_param, ps_name)
            return root
        except (requests.RequestException, RuntimeError) as exc:
            host = url.split("plus.kipris.or.kr")[-1].split("/")[2]
            line = f"  · {host} / {key_param} / {inv_param} / {ps_name} → {exc}"
            if line not in seen:
                seen.add(line)
                errors.append(line)

    raise RuntimeError(
        "KIPRIS API 호출에 모두 실패했습니다.\n"
        + "\n".join(errors[:14])
        + "\n\n진단:\n"
        "  · [31] DEADLINE_HAS_EXPIRED → 키 만료가 아니라 '서비스명이 잘못된 경우'에도 납니다.\n"
        f"    정상 서비스명: {SERVICE} (patUtiliInfoSearchSevice 아님)\n"
        "  · [10] INVALID_REQUEST_PARAMETER → 인증 파라미터는 ServiceKey 입니다(accessKey 아님).\n"
        "  · 그래도 안 되면 plus.kipris.or.kr 마이페이지에서 해당 서비스 신청 승인 여부를 확인하세요."
    )


def diagnose(key: str) -> list[dict]:
    """조합별 성공/실패를 그대로 돌려준다 (UI 진단용)."""
    out = []
    for url, key_param, inv_param, ps_name in _combos():
        params = {**_page_params(ps_name, 1, 5), inv_param: "최낙초"}
        entry = {
            "endpoint": url.split("plus.kipris.or.kr")[-1].split("/")[2],
            "auth": key_param,
            "inventor_param": inv_param,
            "paging": ps_name,
        }
        try:
            root = _try_once(url, key_param, key, params)
            cnt = (
                root.findtext(".//TotalSearchCount")
                or root.findtext(".//totalCount")
                or root.findtext(".//count/totalCount")
                or "?"
            )
            n_items = len(root.findall(".//item"))
            entry.update(ok=True, detail=f"정상 totalCount={cnt}, item={n_items}")
        except (requests.RequestException, RuntimeError) as exc:
            entry.update(ok=False, detail=str(exc)[:130])
        out.append(entry)
    return out


def search_by_inventor(
    name_ko: str,
    service_key: str,
    max_results: int = 300,
) -> list[dict[str, Any]]:
    """발명자 이름으로 특허를 수집한다 (페이지네이션 포함)."""
    if not name_ko:
        return []
    if not service_key:
        raise RuntimeError("KIPRIS 서비스키가 없습니다. config.yaml 의 kipris.key_file 을 확인하세요.")

    out: list[dict[str, Any]] = []
    per_page = 100
    start = 1

    while len(out) < max_results:
        try:
            root = _request(name_ko, service_key, start=start, count=per_page)
        except requests.RequestException as exc:
            raise RuntimeError(f"KIPRIS 요청 실패: {exc}") from exc

        items = root.findall(".//item")
        if not items:
            break

        out.extend(normalize(it) for it in items)
        if len(items) < per_page:
            break
        start += per_page
        if start > 2000:  # 안전장치
            break

    return out[:max_results]


def fetch_inventors(app_no: str, service_key: str) -> list[str]:
    """검색 응답에 발명자가 없을 때 서지상세로 보강한다 (건별 호출 — 느림)."""
    if not app_no or not service_key:
        return []

    key_param = _working[1] if _working else "accessKey"  # 성공한 인증 방식 재사용
    root = None
    for url in DETAIL_ENDPOINTS:
        try:
            resp = requests.get(
                url,
                params={key_param: service_key, "applicationNumber": app_no},
                timeout=TIMEOUT,
            )
            if "code400" in str(resp.url) or "html" in resp.headers.get("Content-Type", "").lower():
                continue
            resp.raise_for_status()
            root = ET.fromstring(resp.content)
            break
        except (requests.RequestException, ET.ParseError):
            continue
    if root is None:
        return []

    # 상세 응답 구조: response.body.item / inventorInfoArray / inventorInfo / name
    # 출원인(applicantInfo)도 name 을 쓰므로 inventorInfo 하위로 한정해야 섞이지 않는다.
    names: list[str] = []
    for container in root.iter():
        if "inventor" not in container.tag.lower():
            continue
        for child in container.iter():
            tag = child.tag.lower()
            if tag.endswith("name") and "eng" not in tag and child.text:
                val = child.text.strip()
                if val:
                    names.append(val)

    if not names:  # 폴백 — 구조가 다른 경우
        for tag in ("InventorName", "inventorName"):
            for el in root.findall(f".//{tag}"):
                if el.text and el.text.strip():
                    names.extend(_split_names(el.text.strip()))

    return list(dict.fromkeys(names))


def enrich_inventors(
    records: list[dict], service_key: str, limit: int = 60
) -> tuple[list[dict], bool]:
    """발명자가 비어 있는 레코드를 상세 조회로 채운다.

    반환: (records, 보강을 실제로 했는지)
    limit: 호출 폭주 방지 상한
    """
    missing = [r for r in records if not r.get("inventors")]
    if not missing:
        return records, False

    for rec in missing[:limit]:
        names = fetch_inventors(rec.get("application_number", ""), service_key)
        if names:
            rec["inventors"] = names
    return records, True
