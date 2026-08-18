"""FastAPI 진입점 — 발명자 포트폴리오 추적 API."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import demo_data, importers, kipris, openalex, portfolio, report, scholar, scoring, trends
from .settings import ROOT, AppConfig, Profile, load_config, parse_profile

app = FastAPI(title="Inventor Tracker · Technology Intelligence", version="2.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND = ROOT / "frontend"
_config: AppConfig | None = None


def get_config() -> AppConfig:
    global _config
    if _config is None:
        _config = load_config()
    return _config


# --------------------------------------------------------------------------
# 요청 모델
# --------------------------------------------------------------------------
class AffiliationIn(BaseModel):
    org: str = ""
    aliases: list[str] = []
    from_: str | None = None
    to: str | None = None
    inherited: bool = False


class ProfileIn(BaseModel):
    name_ko: str
    name_en: str = ""
    scholar_id: str = ""
    openalex_id: str = ""
    affiliation_history: list[dict] = []
    ipc_profile: list[str] = []
    ipc_exclude: list[str] = []
    keywords: list[str] = []
    seed_applications: list[str] = []
    match_threshold: int = 5
    review_threshold: int = 2
    trend_recent_years: int = 3
    demo: bool = False  # KIPRIS 키 없이 실측 샘플로 로직 확인


# --------------------------------------------------------------------------
# 엔드포인트
# --------------------------------------------------------------------------
@app.get("/api/health")
def health():
    cfg = get_config()
    return {
        "ok": True,
        "kipris_key_loaded": bool(cfg.kipris_key),
        "profiles": [p.display_name for p in cfg.profiles],
    }


@app.get("/api/diagnose")
def diagnose():
    """KIPRIS 엔드포인트 조합별 성공/실패를 점검한다.

    404(code400.jsp)가 날 때 어느 조합이 유효한지 바로 확인하기 위한 진단용.
    """
    cfg = get_config()
    if not cfg.kipris_key:
        return {"key_loaded": False, "results": [], "hint": ".env 또는 key_file에서 키를 찾지 못했습니다."}
    return {
        "key_loaded": True,
        "key_length": len(cfg.kipris_key),
        "results": kipris.diagnose(cfg.kipris_key),
    }


@app.get("/api/profiles")
def list_profiles():
    """config.yaml 에 정의된 프리셋 프로필."""
    cfg = get_config()
    return {"profiles": cfg.raw.get("profiles", [])}


@app.get("/api/scholar/search")
def scholar_search(name_en: str, affiliation: str = ""):
    """이름으로 Scholar 프로필 후보 찾기."""
    return {"candidates": scholar.search_profile_id(name_en, affiliation)}


@app.get("/api/openalex/search")
def openalex_search(name: str, affiliation: str = ""):
    """공식 OpenAlex API에서 동명이인 저자 후보를 찾는다."""
    return {"candidates": openalex.search_authors(name, affiliation)}


class TrendRequest(BaseModel):
    records: list[dict]
    target_name: str = ""
    recent_years: int = 3


@app.post("/api/intelligence")
def analyze_records(body: TrendRequest):
    """KIPRIS 외 CSV/JSON·해외 특허 등 정규화 데이터의 범용 분석 진입점."""
    if not body.records:
        raise HTTPException(status_code=400, detail="records가 비어 있습니다.")
    normalized = importers.normalize_records(body.records)
    return trends.build(normalized, body.target_name, body.recent_years)


class PortfolioRequest(BaseModel):
    profiles: list[ProfileIn]


@app.post("/api/portfolio")
def analyze_portfolio(body: PortfolioRequest):
    """최대 10명의 핵심 인물 포트폴리오를 일괄 분석·교차 비교한다."""
    if not body.profiles:
        raise HTTPException(status_code=400, detail="profiles가 비어 있습니다.")
    if len(body.profiles) > 10:
        raise HTTPException(status_code=400, detail="한 번에 최대 10명까지 분석할 수 있습니다.")
    results = [analyze(profile) for profile in body.profiles]
    return {"results": results, "comparison": portfolio.compare(results)}


@app.post("/api/analyze")
def analyze(body: ProfileIn):
    """핵심 엔드포인트 — 특허 수집 + 3층 판별 + 통계."""
    cfg = get_config()
    profile: Profile = parse_profile(body.model_dump())

    demo_mode = body.demo
    enriched = False

    if demo_mode:
        records = demo_data.get(profile.name_ko)
        if not records:
            raise HTTPException(
                status_code=404,
                detail=f"'{profile.name_ko}' 데모 데이터가 없습니다. 최낙초 또는 이준배로 시도하세요.",
            )
    else:
        if not cfg.kipris_key:
            raise HTTPException(
                status_code=400,
                detail="KIPRIS 서비스키를 읽지 못했습니다. .env 또는 config.yaml 의 key_file 을 확인하세요.",
            )
        try:
            records = kipris.search_by_inventor(
                profile.name_ko, cfg.kipris_key, cfg.kipris_max_results
            )
        except RuntimeError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        # 검색 응답에 발명자가 없으면 서지상세로 보강 (Layer 2 전제)
        records, enriched = kipris.enrich_inventors(records, cfg.kipris_key)
    has_inventors = any(r.get("inventors") for r in records)

    result = scoring.classify(records, profile)

    scholar_data = {}
    if profile.openalex_id and not demo_mode:
        scholar_data = openalex.fetch_author(profile.openalex_id, cfg.openalex_max_results)
    elif profile.scholar_id and not demo_mode:
        scholar_data = scholar.fetch_profile(profile.scholar_id, cfg.scholar_max_results)
        scholar_data["source"] = "Google Scholar"

    intelligence = trends.build(
        result["confirmed"], profile.display_name, max(1, min(body.trend_recent_years, 10))
    )

    return {
        "profile": profile.display_name,
        "total_found": len(records),
        "confirmed": result["confirmed"],
        "review": result["review"],
        "rejected": result["rejected"],
        "colleagues": result["colleagues"],
        "threshold": result["threshold"],
        "summary_all": scoring.summarize(records),
        "summary_confirmed": scoring.summarize(result["confirmed"]),
        "scholar": scholar_data,
        "intelligence": intelligence,
        "demo": demo_mode,
        "warnings": (["데모 모드 — 실측 기반 샘플 데이터입니다. 전체 건수가 아닙니다."] if demo_mode else [])
        + ([] if has_inventors else [
            "KIPRIS 응답에 공동발명자 정보가 없습니다. "
            "공동발명자 네트워크(Layer 2) 판별이 비활성 상태이며, 소속·IPC만으로 판정됩니다."
        ]),
        "enriched": enriched,
    }


@app.post("/api/report")
def make_report(body: ProfileIn):
    """분석 실행 후 자기완결 HTML 리포트를 돌려준다.

    외부 리소스를 참조하지 않으므로 파일 하나만 저장하면 어디서든 열린다.
    차트는 인라인 SVG (base64 PNG 대비 약 9배 경량).
    """
    data = analyze(body)
    html_str = report.build(data, body.model_dump())
    filename = f"technology_intelligence_{body.name_ko}_{datetime.now():%Y%m%d}.html"
    quoted = quote(filename)
    return Response(
        content=html_str,
        media_type="text/html; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quoted}"},
    )


@app.post("/api/report.md")
def make_markdown_report(body: ProfileIn):
    """분석 근거를 보존한 Markdown 보고서를 생성한다."""
    data = analyze(body)
    content = report.build_markdown(data, body.model_dump())
    filename = f"technology_intelligence_{body.name_ko}_{datetime.now():%Y%m%d}.md"
    return Response(
        content=content,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


# --------------------------------------------------------------------------
# 정적 파일 (Vue 프론트엔드)
# --------------------------------------------------------------------------
if FRONTEND.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND)), name="static")

    @app.get("/")
    def index():
        return FileResponse(str(FRONTEND / "index.html"))
