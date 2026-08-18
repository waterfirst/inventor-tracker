"""분석 결과 -> 자기완결 HTML 리포트.

차트는 base64 PNG 대신 인라인 SVG로 그린다(파일 크기 약 9배 경량).
외부 리소스를 전혀 참조하지 않으므로 파일 하나만 있으면 어디서든 열린다.
"""
from __future__ import annotations

import html
from datetime import datetime
from typing import Any

# Catppuccin Mocha
C = {
    "bg": "#1e1e2e", "mantle": "#181825", "crust": "#11111b",
    "s0": "#313244", "s1": "#45475a",
    "text": "#cdd6f4", "sub": "#a6adc8", "dim": "#7f849c",
    "blue": "#89b4fa", "green": "#a6e3a1", "red": "#f38ba8",
    "yellow": "#f9e2af", "mauve": "#cba6f7", "peach": "#fab387", "teal": "#94e2d5",
}


def esc(s: Any) -> str:
    return html.escape(str(s or ""))


def _fmt_date(s: str) -> str:
    s = (s or "").strip()
    if len(s) == 8 and s.isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:]}"
    return s


# --------------------------------------------------------------------------
# SVG 차트
# --------------------------------------------------------------------------
def bar_chart(rows: list[tuple[str, int]], color_fn=None, width: int = 700,
              label_w: int = 210, row_h: int = 26) -> str:
    """가로 막대. rows = [(라벨, 값)]"""
    if not rows:
        return f'<p style="color:{C["dim"]}">데이터 없음</p>'

    top = max(v for _, v in rows) or 1
    bar_w = width - label_w - 60
    height = len(rows) * row_h + 12
    out = [f'<svg viewBox="0 0 {width} {height}" role="img">']

    for i, (name, val) in enumerate(rows):
        y = i * row_h
        color = color_fn(name) if color_fn else C["blue"]
        w = max(2, int(val / top * bar_w))
        short = name if len(name) <= 20 else name[:19] + "…"
        out.append(
            f'<text x="0" y="{y + 17}" font-size="12.5" fill="{C["text"]}">{esc(short)}'
            f'<title>{esc(name)}</title></text>'
            f'<rect x="{label_w}" y="{y + 4}" width="{w}" height="17" rx="3" fill="{color}"/>'
            f'<text x="{label_w + w + 8}" y="{y + 17}" font-size="12" '
            f'fill="{color}" font-weight="700">{val}</text>'
        )
    out.append("</svg>")
    return "".join(out)


def year_chart(rows: list[tuple[str, int]], width: int = 700, height: int = 170) -> str:
    """연도별 세로 막대."""
    rows = [(y, c) for y, c in rows if y]
    if not rows:
        return f'<p style="color:{C["dim"]}">데이터 없음</p>'

    top = max(c for _, c in rows) or 1
    n = len(rows)
    slot = (width - 40) / n
    bw = max(3, min(slot - 4, 26))
    base = height - 34
    out = [f'<svg viewBox="0 0 {width} {height}" role="img">']
    out.append(f'<line x1="20" y1="{base}" x2="{width - 20}" y2="{base}" '
               f'stroke="{C["s1"]}" stroke-width="1"/>')

    for i, (year, cnt) in enumerate(rows):
        x = 20 + i * slot + (slot - bw) / 2
        h = max(2, cnt / top * (base - 20))
        out.append(
            f'<rect x="{x:.1f}" y="{base - h:.1f}" width="{bw:.1f}" height="{h:.1f}" '
            f'rx="2" fill="{C["green"]}"><title>{esc(year)}: {cnt}건</title></rect>'
        )
        if n <= 26 or i % 2 == 0:
            out.append(
                f'<text x="{x + bw / 2:.1f}" y="{base + 15}" font-size="9.5" '
                f'fill="{C["dim"]}" text-anchor="middle">{esc(year[2:])}</text>'
            )
    out.append("</svg>")
    return "".join(out)


def verdict_bar(confirmed: int, review: int, rejected: int, width: int = 700) -> str:
    """판정 결과 누적 막대."""
    total = confirmed + review + rejected or 1
    segs = [
        (confirmed, C["green"], "본인 확정"),
        (review, C["yellow"], "확인 필요"),
        (rejected, C["red"], "배제"),
    ]
    out = [f'<svg viewBox="0 0 {width} 66" role="img">']
    x = 0
    for val, color, label in segs:
        w = val / total * width
        if w <= 0:
            continue
        out.append(f'<rect x="{x:.1f}" y="8" width="{w:.1f}" height="34" fill="{color}">'
                   f'<title>{label}: {val}건</title></rect>')
        if w > 62:
            out.append(
                f'<text x="{x + w / 2:.1f}" y="30" font-size="12.5" fill="{C["crust"]}" '
                f'text-anchor="middle" font-weight="700">{label} {val}</text>'
            )
        x += w
    out.append(f'<text x="0" y="60" font-size="11.5" fill="{C["dim"]}">'
               f'전체 {total}건 중 본인 확정 {confirmed}건 '
               f'({confirmed / total * 100:.0f}%)</text></svg>')
    return "".join(out)


# --------------------------------------------------------------------------
# 테이블
# --------------------------------------------------------------------------
def patent_table(records: list[dict], limit: int = 300, show_reason: bool = True) -> str:
    if not records:
        return f'<p style="color:{C["dim"]};padding:16px">해당 없음</p>'

    rows = []
    for r in records[:limit]:
        score = r.get("_score", 0)
        cls = "hi" if score >= 5 else ("mid" if score >= 2 else "lo")
        reason = " · ".join(r.get("_reasons", []))
        reason_html = (f'<div class="why">{esc(reason)}</div>'
                       if show_reason and reason else "")
        ipc = ", ".join(r.get("ipc_codes", [])[:2])
        url = r.get("url", "")
        title = esc(r.get("title", ""))
        title_html = (f'<a href="{esc(url)}" target="_blank" rel="noopener">{title}</a>'
                      if url else title)
        rows.append(
            f"<tr><td><span class='sc {cls}'>{score}</span></td>"
            f"<td>{title_html}{reason_html}</td>"
            f"<td>{esc(r.get('applicant', ''))}</td>"
            f"<td>{esc(_fmt_date(r.get('application_date', '')))}</td>"
            f"<td>{esc(r.get('register_status', ''))}</td>"
            f"<td class='ipc'>{esc(ipc)}</td></tr>"
        )

    more = ""
    if len(records) > limit:
        more = (f'<p style="color:{C["dim"]};font-size:.82rem;margin-top:8px">'
                f'… 외 {len(records) - limit}건 (지면 관계상 생략)</p>')

    return (
        '<div class="tbl"><table><thead><tr>'
        '<th style="width:52px">점수</th><th>발명의 명칭</th>'
        '<th style="width:150px">출원인</th><th style="width:92px">출원일</th>'
        '<th style="width:60px">상태</th><th style="width:96px">IPC</th>'
        "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>" + more
    )


def paper_table(papers: list[dict]) -> str:
    if not papers:
        return f'<p style="color:{C["dim"]};padding:16px">논문 없음</p>'
    rows = [
        f"<tr><td><a href='{esc(p.get('url'))}' target='_blank' rel='noopener'>"
        f"{esc(p.get('title'))}</a></td>"
        f"<td>{esc(p.get('venue'))}</td><td>{esc(p.get('year'))}</td>"
        f"<td style='text-align:right'>{esc(p.get('citations'))}</td></tr>"
        for p in papers
    ]
    return (
        '<div class="tbl"><table><thead><tr><th>제목</th>'
        '<th style="width:210px">게재처</th><th style="width:56px">연도</th>'
        '<th style="width:56px">인용</th></tr></thead><tbody>'
        + "".join(rows) + "</tbody></table></div>"
    )


def intelligence_block(intel: dict) -> str:
    """근거 추적형 기술 인텔리전스 섹션."""
    if not intel:
        return ""
    scope = intel.get("scope") or {}
    quality = intel.get("data_quality") or {}
    fields = quality.get("fields") or {}
    eras = intel.get("technology_eras") or []
    changes = intel.get("change_points") or []
    emerging = intel.get("emerging_topics") or []
    network = intel.get("network") or {}
    summaries = intel.get("executive_summary") or []
    method = intel.get("methodology") or {}

    summary_html = "".join(f"<li>{esc(line)}</li>" for line in summaries)
    era_rows = []
    for era in eras:
        ipc = ", ".join(x[0] for x in era.get("dominant_ipc", [])) or "—"
        terms = ", ".join(x[0] for x in era.get("top_terms", [])) or "—"
        orgs = ", ".join(x[0] for x in era.get("organizations", [])) or "—"
        team = ", ".join(x[0] for x in era.get("lead_collaborators", [])[:3]) or "—"
        era_rows.append(
            f"<tr><td><b>{era.get('start_year')}–{era.get('end_year')}</b></td>"
            f"<td>{era.get('patents', 0)}</td><td>{esc(ipc)}</td><td>{esc(terms)}</td>"
            f"<td>{esc(orgs)}</td><td>{esc(team)}</td><td>{esc(era.get('confidence'))}</td></tr>"
        )

    change_rows = []
    for item in changes:
        evidence = ", ".join(item.get("evidence_ids", [])[:4])
        change_rows.append(
            f"<tr><td><b>{item.get('year')}</b></td><td>{item.get('score')}/100</td>"
            f"<td>{esc(' · '.join(item.get('signals', [])))}</td>"
            f"<td>{esc(item.get('from_ipc'))} → {esc(item.get('to_ipc'))}</td>"
            f"<td>{esc(item.get('from_org'))} → {esc(item.get('to_org'))}</td>"
            f"<td>{esc(item.get('confidence'))}</td><td class='ev'>{esc(evidence)}</td></tr>"
        )

    signal_rows = []
    for item in emerging:
        evidence = ", ".join(item.get("evidence_ids", [])[:4])
        signal_rows.append(
            f"<tr><td><b>{esc(item.get('topic'))}</b><div class='why'>{esc(item.get('kind'))}</div></td>"
            f"<td>{esc(item.get('status'))}</td><td>{item.get('recent_count', 0)}</td>"
            f"<td>{item.get('baseline_count', 0)}</td><td>{item.get('lift', 0)}×</td>"
            f"<td>{item.get('signal_strength', 0)}/100</td><td class='ev'>{esc(evidence)}</td></tr>"
        )

    org_rows = []
    for item in network.get("organizations", [])[:10]:
        ipc = ", ".join(x[0] for x in item.get("top_ipc", []))
        org_rows.append(
            f"<tr><td>{esc(item.get('organization'))}</td><td>{item.get('from_year') or '—'}–"
            f"{item.get('to_year') or '—'}</td><td>{item.get('patents', 0)}</td><td>{esc(ipc)}</td></tr>"
        )

    return f"""
<h2>기술개발 인텔리전스 — 근거 기반 추론</h2>
<div class="alert inference"><b>해석 원칙:</b> 특허 공개 데이터에서 관찰되는 포트폴리오 변화 신호다.
비공개 프로젝트명·실제 조직 개편을 단정하지 않으며, 원문 ID를 통해 재검증할 수 있다.</div>
<div class="kpis">
  {_kpi("분석 기간", f"{scope.get('from_year') or '—'}–{scope.get('to_year') or '—'}", C['blue'], f"확정 특허 {scope.get('records', 0)}건")}
  {_kpi("데이터 품질", f"{quality.get('overall', 0)}점", C['green'], f"등급 {quality.get('grade', '—')}")}
  {_kpi("변화점 후보", len(changes), C['yellow'], "IPC·주제·조직·팀 복합")}
  {_kpi("상승 신호", len(emerging), C['peach'], f"최근 {scope.get('recent_years', 3)}년")}
  {_kpi("팀 노드", len(network.get('nodes', [])), C['mauve'], f"연결 {len(network.get('edges', []))}개")}
</div>
<div class="card"><h3>경영진 요약</h3><ul class="summary">{summary_html}</ul></div>

<h3>R&amp;D 기술 구간</h3>
<div class="tbl"><table><thead><tr><th>기간</th><th>특허</th><th>중심 IPC</th>
<th>주요 주제어</th><th>출원인</th><th>핵심 협업자</th><th>신뢰도</th></tr></thead>
<tbody>{''.join(era_rows)}</tbody></table></div>

<h3>변화점 후보</h3>
<div class="tbl"><table><thead><tr><th>연도</th><th>강도</th><th>변화 신호</th>
<th>IPC</th><th>출원인</th><th>신뢰도</th><th>근거 ID</th></tr></thead>
<tbody>{''.join(change_rows) or '<tr><td colspan="7">통계적으로 두드러진 변화점 없음</td></tr>'}</tbody></table></div>

<h3>최근 상승 기술 신호</h3>
<div class="tbl"><table><thead><tr><th>기술</th><th>구분</th><th>최근</th><th>과거</th>
<th>Lift</th><th>강도</th><th>근거 ID</th></tr></thead>
<tbody>{''.join(signal_rows) or '<tr><td colspan="7">최근 상승 신호를 계산할 데이터 부족</td></tr>'}</tbody></table></div>

<h3>조직–기술 활동 구간</h3>
<div class="tbl"><table><thead><tr><th>출원인</th><th>관측 기간</th><th>특허</th><th>중심 IPC</th></tr></thead>
<tbody>{''.join(org_rows)}</tbody></table></div>

<div class="card methodology"><b>재현 가능한 계산법</b><br>
변화점: {esc(method.get('change_detection'))}<br>
상승 신호: {esc(method.get('emerging_signal'))}<br>
한계: {esc(method.get('limitation'))}<br>
필드 완전성 — 출원일 {fields.get('date', 0)}%, IPC {fields.get('ipc', 0)}%,
공동발명자 {fields.get('inventors', 0)}%, 초록 {fields.get('abstract', 0)}%, 출원인 {fields.get('applicant', 0)}%</div>
"""


def build_markdown(data: dict, profile: dict) -> str:
    """분석 결과를 감사·재가공에 적합한 Markdown으로 직렬화한다."""
    name = data.get("profile", "")
    intel = data.get("intelligence") or {}
    scope = intel.get("scope") or {}
    quality = intel.get("data_quality") or {}
    lines = [
        f"# {name} — 기술개발 트렌드 인텔리전스",
        "",
        f"- 생성일: {datetime.now():%Y-%m-%d %H:%M}",
        f"- 분석 범위: {scope.get('from_year') or '—'}–{scope.get('to_year') or '—'} / 확정 특허 {scope.get('records', 0)}건",
        f"- 데이터 품질: {quality.get('overall', 0)}/100 (등급 {quality.get('grade', '—')})",
        f"- 동명이인 판정: 확정 {len(data.get('confirmed', []))} / 검토 {len(data.get('review', []))} / 배제 {len(data.get('rejected', []))}",
        "",
        "> 공개 특허에서 관찰되는 후보 신호입니다. 비공개 프로젝트나 실제 조직 개편을 단정하지 않습니다.",
        "",
        "## 핵심 해석",
        "",
    ]
    lines.extend(f"- {item}" for item in intel.get("executive_summary", []))
    lines.extend(["", "## R&D 기술 구간", "", "| 기간 | 특허 | 중심 IPC | 주제어 | 출원인 | 신뢰도 |", "|---|---:|---|---|---|---|"])
    for era in intel.get("technology_eras", []):
        ipc = ", ".join(x[0] for x in era.get("dominant_ipc", []))
        terms = ", ".join(x[0] for x in era.get("top_terms", [])[:5])
        orgs = ", ".join(x[0] for x in era.get("organizations", []))
        lines.append(f"| {era.get('start_year')}–{era.get('end_year')} | {era.get('patents')} | {ipc} | {terms} | {orgs} | {era.get('confidence')} |")
    lines.extend(["", "## 변화점 후보", "", "| 연도 | 강도 | 신호 | IPC | 출원인 | 신뢰도 | 근거 ID |", "|---:|---:|---|---|---|---|---|"])
    for item in intel.get("change_points", []):
        signals = " · ".join(item.get("signals", []))
        evidence = ", ".join(item.get("evidence_ids", []))
        lines.append(
            f"| {item.get('year')} | {item.get('score')}/100 | {signals} | {item.get('from_ipc')} → {item.get('to_ipc')} | "
            f"{item.get('from_org')} → {item.get('to_org')} | {item.get('confidence')} | {evidence} |"
        )
    lines.extend(["", "## 최근 상승 신호", "", "| 기술 | 유형 | 최근/과거 | Lift | 강도 | 근거 ID |", "|---|---|---:|---:|---:|---|"])
    for item in intel.get("emerging_topics", []):
        evidence = ", ".join(item.get("evidence_ids", []))
        lines.append(
            f"| {item.get('topic')} | {item.get('kind')}·{item.get('status')} | {item.get('recent_count')}/{item.get('baseline_count')} | "
            f"{item.get('lift')}× | {item.get('signal_strength')}/100 | {evidence} |"
        )
    method = intel.get("methodology") or {}
    lines.extend([
        "", "## 방법과 한계", "",
        f"- 변화점: {method.get('change_detection', '')}",
        f"- 상승 신호: {method.get('emerging_signal', '')}",
        f"- 근거 정책: {method.get('evidence_policy', '')}",
        f"- 한계: {method.get('limitation', '')}",
        "", "## 확정 특허", "",
    ])
    for rec in data.get("confirmed", []):
        lines.append(
            f"- [{rec.get('title', '')}]({rec.get('url', '')}) — {rec.get('applicant', '')}, "
            f"{rec.get('application_date', '')}, {', '.join(rec.get('ipc_codes', [])[:3])}"
        )
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------
# 리포트 조립
# --------------------------------------------------------------------------
def _kpi(label: str, value: Any, color: str, note: str = "") -> str:
    return (f'<div class="kpi"><div class="l">{esc(label)}</div>'
            f'<div class="v" style="color:{color}">{esc(value)}</div>'
            f'<div class="n">{esc(note)}</div></div>')


def build(data: dict, profile: dict) -> str:
    """분석 응답(dict) -> 완성된 HTML 문자열."""
    name = data.get("profile", "")
    conf = data.get("confirmed", [])
    review = data.get("review", [])
    rej = data.get("rejected", [])
    total = data.get("total_found", 0)
    s_all = data.get("summary_all", {})
    s_conf = data.get("summary_confirmed", {})
    scholar = data.get("scholar") or {}
    intelligence = data.get("intelligence") or {}
    metrics = scholar.get("metrics") or {}
    papers = scholar.get("papers") or []
    sch_patents = scholar.get("patents") or []
    colleagues = data.get("colleagues", [])
    ratio = round(len(conf) / total * 100) if total else 0
    intel_html = intelligence_block(intelligence)

    ipc_profile = [s.upper() for s in (profile.get("ipc_profile") or [])]
    ipc_exclude = [s.upper() for s in (profile.get("ipc_exclude") or [])]

    def ipc_color(nm: str) -> str:
        u = nm.upper()
        if u in ipc_exclude:
            return C["red"]
        if u in ipc_profile:
            return C["green"]
        return C["s1"]

    def appl_color(nm: str) -> str:
        hits = sum(1 for r in conf if r.get("applicant") == nm)
        miss = sum(1 for r in rej if r.get("applicant") == nm)
        if hits and not miss:
            return C["green"]
        if miss and not hits:
            return C["red"]
        return C["yellow"]

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    warn = "".join(f'<div class="alert">{esc(w)}</div>' for w in data.get("warnings", []))

    # 소속 이력 흐름
    affs = profile.get("affiliation_history") or []
    flow = ""
    if affs:
        parts = []
        for a in affs:
            span = ""
            if a.get("from"):
                span = f" <span style='color:{C['dim']}'>({a['from']}~{a.get('to') or '현재'})</span>"
            tag = " ⟲" if a.get("inherited") else ""
            parts.append(f"<span class='node'>{esc(a.get('org', ''))}{tag}{span}</span>")
        flow = ('<div class="flow">' + '<span class="arr">→</span>'.join(parts) + "</div>")

    scholar_block = ""
    scholar_source = scholar.get("source") or "Google Scholar"
    if metrics or papers:
        scholar_block = f"""
<h2>논문 ({esc(scholar_source)})</h2>
<div class="kpis">
  {_kpi("총 피인용", metrics.get("citations", "—"), C["green"], f'최근 {metrics.get("citations_recent", "—")}')}
  {_kpi("h-index", metrics.get("h_index", "—"), C["mauve"], f'최근 {metrics.get("h_index_recent", "—")}')}
  {_kpi("i10-index", metrics.get("i10_index", "—"), C["peach"], f'최근 {metrics.get("i10_index_recent", "—")}')}
  {_kpi("저널·학회 논문", len(papers), C["blue"], f"특허 {len(sch_patents)}건 분리됨")}
</div>
<div class="note">Scholar 프로필에는 US Patent 가 함께 등록된다.
이 리포트는 특허 {len(sch_patents)}건을 분리해 논문만 집계했다.</div>
{paper_table(papers)}"""

    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{esc(name)} 발명자 포트폴리오</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:{C['bg']};color:{C['text']};
 font-family:"Malgun Gothic","맑은 고딕","Noto Sans KR",sans-serif;
 line-height:1.65;padding:36px 20px}}
.wrap{{max-width:1180px;margin:0 auto}}
header{{border-bottom:2px solid {C['s0']};padding-bottom:20px;margin-bottom:30px}}
h1{{font-size:1.8rem;color:{C['blue']};letter-spacing:-.5px}}
.sub{{color:{C['dim']};font-size:.86rem;margin-top:6px}}
h2{{font-size:1.25rem;color:{C['mauve']};margin:42px 0 16px;
 padding-left:11px;border-left:4px solid {C['mauve']}}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));
 gap:12px;margin:18px 0}}
.kpi{{background:{C['mantle']};border:1px solid {C['s0']};border-radius:10px;padding:16px}}
.kpi .l{{font-size:.75rem;color:{C['dim']}}}
.kpi .v{{font-size:1.75rem;font-weight:700;margin-top:4px}}
.kpi .n{{font-size:.72rem;color:{C['dim']};margin-top:2px}}
.card{{background:{C['mantle']};border:1px solid {C['s0']};
 border-radius:12px;padding:22px;margin:18px 0}}
h3{{font-size:1rem;color:{C['teal']};margin:24px 0 10px}}
.summary{{padding-left:22px;color:{C['sub']}}}.summary li{{margin:6px 0}}
.ev{{font-family:Consolas,monospace;font-size:.67rem;max-width:220px;word-break:break-all}}
.inference{{border-left-color:{C['blue']}}}.methodology{{font-size:.8rem;color:{C['dim']}}}
svg{{width:100%;height:auto;display:block}}
.tbl{{max-height:620px;overflow:auto;border:1px solid {C['s0']};
 border-radius:10px;margin-top:12px}}
table{{width:100%;border-collapse:collapse;font-size:.84rem}}
th{{background:{C['s0']};text-align:left;padding:9px 11px;
 position:sticky;top:0;font-size:.78rem;z-index:1}}
td{{padding:8px 11px;border-bottom:1px solid {C['s0']};
 color:{C['sub']};vertical-align:top}}
tr:hover td{{background:rgba(69,71,90,.3)}}
td.ipc{{font-size:.75rem}}
a{{color:{C['blue']};text-decoration:none}} a:hover{{text-decoration:underline}}
.sc{{display:inline-block;min-width:26px;text-align:center;padding:2px 6px;
 border-radius:5px;font-weight:700;font-size:.79rem}}
.sc.hi{{background:rgba(166,227,161,.18);color:{C['green']}}}
.sc.mid{{background:rgba(249,226,175,.18);color:{C['yellow']}}}
.sc.lo{{background:rgba(243,139,168,.18);color:{C['red']}}}
.why{{font-size:.73rem;color:{C['dim']};margin-top:3px}}
.alert{{border-left:3px solid {C['yellow']};background:rgba(249,226,175,.08);
 padding:11px 15px;border-radius:0 7px 7px 0;margin-bottom:12px;
 font-size:.85rem;color:{C['sub']}}}
.note{{font-size:.85rem;color:{C['dim']};margin:10px 0}}
.flow{{display:flex;align-items:center;gap:9px;flex-wrap:wrap;margin:14px 0;font-size:.88rem}}
.flow .node{{background:{C['s0']};padding:7px 14px;border-radius:7px;color:{C['text']}}}
.flow .arr{{color:{C['dim']}}}
footer{{margin-top:54px;padding-top:20px;border-top:1px solid {C['s0']};
 color:{C['dim']};font-size:.8rem;text-align:center}}
@media print{{body{{background:#fff;color:#000}} .tbl{{max-height:none}}}}
</style></head><body><div class="wrap">

<header>
  <h1>{esc(name)} — 기술개발 트렌드 인텔리전스</h1>
  <div class="sub">KIPRIS 특허 · OpenAlex/Google Scholar 학술정보 &nbsp;|&nbsp; 생성 {esc(now)}</div>
</header>

{warn}
{flow}

<div class="kpis">
  {_kpi("이름 검색 결과", total, C["dim"], "동명이인 포함")}
  {_kpi("본인 확정", len(conf), C["green"], f"{ratio}%")}
  {_kpi("확인 필요", len(review), C["yellow"], "사람 검토 대상")}
  {_kpi("배제", len(rej), C["red"], "동명이인 추정")}
  {_kpi("판정 임계값", data.get("threshold", 5), C["blue"], "점 이상 확정")}
</div>

<div class="card">{verdict_bar(len(conf), len(review), len(rej))}</div>

{intel_html}

<h2>출원인 분포</h2>
<div class="card">{bar_chart(s_all.get("applicants", []), appl_color)}
<div class="note">초록 = 본인 확정분, 빨강 = 배제분, 노랑 = 혼재.
소속 이력에 등록된 기관은 기간이 맞으면 가점된다.</div></div>

<h2>기술 분야 (IPC 서브클래스)</h2>
<div class="card">{bar_chart(s_all.get("ipc", []), ipc_color)}
<div class="note">초록 = 주력 분야, 빨강 = 제외 지정 분야.
프로파일과 무관한 IPC 는 감점되어 동명이인이 걸러진다.</div></div>

<h2>연도별 출원 추이 — 본인 확정분</h2>
<div class="card">{year_chart(s_conf.get("years", []))}</div>

<h2>공동발명자 네트워크</h2>
<div class="card">{bar_chart([(n, c) for n, c in colleagues[:15]],
                             lambda _: C["mauve"])}
<div class="note">시드 특허에서 출발해 전파된 동료 집합이다.
소속이 바뀌어도 함께 움직이므로, 동명이인 판별의 가장 강한 신호다.</div></div>

<h2>본인 확정 특허 ({len(conf)}건)</h2>
{patent_table(conf)}

<h2>확인 필요 ({len(review)}건)</h2>
<div class="note">임계값에 못 미쳤지만 완전히 배제하기도 어려운 건이다. 직접 확인이 필요하다.</div>
{patent_table(review)}

<h2>배제 — 동명이인 추정 ({len(rej)}건)</h2>
{patent_table(rej, limit=60)}

{scholar_block}

<footer>
  Inventor Tracker — 신원분리 · 기술 변화점 · 상승 신호 · 조직/팀 네트워크<br>
  데이터 출처: KIPRIS · OpenAlex 또는 Google Scholar | 모든 추론은 공개 데이터 기반 후보 신호
</footer>
</div></body></html>"""
