# Inventor Tracker 2.0 — 기술개발 트렌드 인텔리전스

Vue 3 + FastAPI 기반의 근거 추적형 R&D 인텔리전스 도구다. 발명자 이름으로 특허·논문을
모아 **동명이인을 3층으로 분리**한 뒤, 특정 인물과 주변 협업자의 공개 포트폴리오에서
기술 변화점·최근 상승 신호·조직/팀 이동 후보를 계산한다.

> 핵심 원칙: 특허로 경쟁사의 비공개 프로젝트나 실제 조직도를 단정하지 않는다.
> 모든 추론은 원문 특허 ID, 데이터 완전성, 신뢰도를 함께 보여 주는 **검증 대상 후보 신호**다.

## 2.0에서 추가된 것

| 기능 | 결과 |
|---|---|
| R&D 구간 분할 | IPC·제목/초록·출원인·공동발명자 분포가 달라지는 시점을 기술 구간으로 정리 |
| 변화점 탐지 | 3년 전후 창의 Jensen–Shannon divergence를 0~100 신호로 산출 |
| 상승 기술 | 최근 1~10년과 과거 기준창을 문서 수로 정규화해 신규/가속 IPC·주제어 탐지 |
| 조직·팀 네트워크 | 발명자–발명자, 발명자–출원인 연결과 활동 기간·중심 IPC 계산 |
| 근거 장부 | 변화점·상승 신호마다 원문 application/publication ID 보존 |
| 데이터 품질 | 출원일·IPC·공동발명자·초록·출원인 완전성을 등급화 |
| 학술 데이터 | OpenAlex 공식 API 우선, Google Scholar ID 방식은 기존 호환 경로로 유지 |
| 범용 입력 | KIPRIS뿐 아니라 EPO/USPTO/Lens/CSV 변환 JSON을 공통 스키마로 정규화 |
| 다중 인물 비교 | 최대 10명의 공통/독점 IPC, 공통 협업자·출원인, 통합 타임라인 비교 |
| 보고서 | 외부 리소스 없는 HTML + 감사/재가공용 Markdown |

---

## 실행

### 1) KIPRIS 서비스키 준비

[plus.kipris.or.kr](https://plus.kipris.or.kr) → **데이터 신청 → Open API**
→ **"특허·실용 공개·등록공보"** 신청 (월 1,000회 무료, 결제금액 0원)
→ 승인 후 **마이페이지 → API KEY 관리**에서 REST AccessKey 확인

> **주의 1.** *Bulk Data* 가 아니라 *Open API* 다. Bulk 는 수백만원짜리 별도 상품이다.
> **주의 2.** 서비스 이용기간이 끝나면 `DEADLINE_HAS_EXPIRED` 오류가 난다.
> 이때 키를 재발급해도 소용없다 — **서비스를 재신청**해야 한다.

`.env.example` 을 `.env` 로 복사하고 키를 넣는다.

```
KIPRIS_SERVICE_KEY=발급받은_키
# 선택: 공식 학술 API 운영용
OPENALEX_API_KEY=
OPENALEX_CONTACT_EMAIL=
```

### 2) 서버 실행

Windows 는 `run.bat` 더블클릭이면 끝난다 (가상환경 생성 → 설치 → 기동 → 브라우저 오픈).

Linux/macOS는 다음과 같이 실행한다.

```bash
bash run.sh
# 외부 접속이 필요할 때만 명시적으로 변경
INVENTOR_TRACKER_HOST=0.0.0.0 INVENTOR_TRACKER_PORT=8000 bash run.sh
```

PowerShell 에서 직접 하려면:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --port 8000
```

접속: **http://127.0.0.1:8000**
연결 점검: **http://127.0.0.1:8000/api/diagnose**

> Python 3.10 이상. 패키지 버전을 고정하면 최신 Python 에서 wheel 이 없어
> Rust 빌드로 넘어가 실패하므로, `requirements.txt` 는 의도적으로 버전을 고정하지 않는다.

키가 없어도 **데모 모드** 버튼으로 판별 로직을 확인할 수 있다 (실측 기반 샘플 내장).

---

## 왜 3층인가 — 실측 근거

이름만으로는 안 된다. 소속만으로도 안 된다. 실제 데이터가 그렇게 나왔다.

| | 최낙초 | 이준배 |
|---|---|---|
| 이름 검색 | 154건 | 253건 |
| 본인 | **154건 (거의 100%)** | **93건 (37%)** |
| 문제 유형 | 소속이 3번 바뀜 | 동명이인 10명 이상 |

**최낙초** — 삼성전자(55) → 삼성디스플레이(34) → TCL China Star(1).
입사 후 분사, 그리고 LCD 사업 매각으로 권리 일부가 넘어갔다.
`affiliations: ["삼성디스플레이"]` 로 필터하면 **56건이 탈락**한다. 재현율 38%.

**이준배** — 코스맥스(88) 외에 삼성SDI(32)·페트로욱시(13)·LS일렉트릭(7) 등 완전히 다른 사람들.
IPC가 A61K(화장품) 73건 vs H01J(전자관) 24건으로 갈린다.

---

## 판별 로직

| Layer | 신호 | 점수 |
|---|---|---|
| 2 | 공동발명자 2명 이상 겹침 | **+4** |
| 1 | 소속 이력 기간 일치 | **+3** |
| 2 | 공동발명자 1명 겹침 | +2 |
| 3 | IPC 주력 분야 | +2 |
| 3 | IPC 인접 분야 | +1 |
| — | 연구 키워드 (최대 +2) | +1 |
| 3 | **IPC 프로파일 무관 / 제외 목록** | **−2** |

- **≥ 5점** 본인 확정
- **2~4점** 확인 필요
- **< 2점** 배제

### Layer 1 — 소속 이력

소속을 리스트가 아니라 **기간이 붙은 이력**으로 받는다.

```yaml
affiliation_history:
  - org: "삼성전자"
    from: 2005-01
    to: 2012-04
  - org: "삼성디스플레이"
    from: 2012-04
    to: null            # 현재
  - org: "TCL China Star"
    inherited: true     # 사업 양수로 권리 이전 — 기간 무관
```

### Layer 2 — 공동발명자 네트워크 (핵심)

시드 특허에서 동료 집합을 만들고, 미판정 특허와의 교집합으로 점수를 준다.
확정될 때마다 동료 집합을 넓혀 수렴할 때까지 반복한다.

**소속이 바뀌어도 같이 일한 동료는 따라간다.** 이게 소속 기반 필터가 못 하는 일이다.
반대로 동명이인은 공동발명자 교집합이 거의 0이다 —
실측에서 코스맥스 88건과 삼성SDI 32건의 공동발명자 교집합은 **0명**이었다.

### Layer 3 — IPC 기술 프로파일

주력 IPC 서브클래스와 대조하고, **무관하면 감점(−2)** 한다.
감점이 핵심이다. 이준배의 H01J 24건이 여기서 확실히 배제된다.

실측: `IPC=[A61K]` 필터 하나로 77건이 걸러졌고 **오염 0건**이었다.

---

## 화면 구성

| 탭 | 내용 |
|---|---|
| 본인 확정 / 확인 필요 / 배제 | 점수와 **판정 근거**가 건별로 표시된다 |
| 통계 | 출원인 분포, IPC 분포, 연도별 출원 추이 |
| 기술 트렌드 | R&D 구간, 변화점, 최근 상승 IPC/주제어, 근거 ID |
| 공동발명자 | 전파로 확장된 동료 집합 |
| Scholar | OpenAlex 또는 Google Scholar 논문 (Scholar 특허 자동 분리) |

---

## 설정

`config.yaml` 에 프로필을 정의한다. 프리셋으로 최낙초·이준배가 들어 있고,
UI 상단 버튼으로 즉시 불러온다.

키 로딩 우선순위는 `환경변수 KIPRIS_SERVICE_KEY` → `.env` → `config.yaml 의 key_file` 이다.

> API 키는 **`.env` 에만** 둔다. `.gitignore` 로 차단돼 있다.
> 커밋·로그·채팅에 넣지 말 것. 노출되면 즉시 재발급.

## 실제 동작 결과

2026-08-09 기준 실측이다.

| | 최낙초 | 이준배 |
|---|---|---|
| 이름 검색 | 154 | 252 |
| 본인 확정 | ~154 (거의 100%) | **85** |
| 확인 필요 | — | 6 |
| 배제 | 1 | **161** |
| 본인 비율 | ~100% | **34%** |

이준배의 34% 가 이 도구의 존재 이유다. 이름만으로 검색하면 252건이 나오지만
실제 본인 것은 3분의 1뿐이고, 나머지는 삼성SDI·페트로욱시·LS일렉트릭·
국립과학수사연구원 등 최소 10명의 동명이인이다.

KIPRIS 웹 검색식으로 교차검증한 값(93건)과 앱 결과(85 확정 + 6 검토 = 91)가 일치한다.

---

## 알아둘 것

**KIPRIS 응답에 공동발명자가 없으면** Layer 2가 비활성화되고 화면에 경고가 뜬다.
이 경우 서지상세 API로 자동 보강을 시도한다(최대 60건, 느림).
보강해도 안 되면 소속·IPC만으로 판정하며, 정확도가 떨어진다.

**학술 데이터** 는 UI에서 OpenAlex Author ID 후보를 먼저 확인하는 방식을 권장한다.
Google Scholar ID가 이미 있으면 기존 호환 입력으로 사용할 수 있다. Scholar 직접 요청은 공식 API가
아니므로 차단·HTML 변경 위험이 있고, OpenAlex의 저자 분리도 완벽하지 않으므로 후보의 소속과 문헌을 확인한다.

**US Patent 자동 분리** — Scholar 프로필 문헌의 상당수가 특허다.
최낙초의 경우 100여 건 중 실제 논문은 8건뿐이었다. 분리하지 않으면 논문 수가 10배 부풀려진다.

---

## KIPRIS 검색식 참고

웹에서 직접 확인할 때 쓴다. **발명자는 `IN=` 이다. `IV=` 는 0건 나온다.**

```
IN=[이준배]                                    → 253
IN=[이준배]*AP=[코스맥스]                       →  88
IN=[이준배]*IPC=[A61K]                         →  77   (오염 0)
IN=[이준배]*IPC=[A61K]*!AP=[코스맥스]           →   5   (= 아모레퍼시픽)
IN=[이준배]*(IPC=[A61K]+AP=[코스맥스]+AP=[아모레퍼시픽]) → 93  ← 정답
```

연산자: `*` AND · `+` OR · `!` NOT · `AD=[20090101~20261231]` 기간

---

## 범용 데이터 분석 API

KIPRIS가 아닌 특허 내보내기도 `/api/intelligence`에 넣을 수 있다. 필드명은 대소문자·공백을
정규화하며 `assignee/출원인`, `inventor/발명자`, `filing_date/출원일`, `ipc/cpc` 등의 별칭을 지원한다.

```json
POST /api/intelligence
{
  "target_name": "Target Inventor",
  "recent_years": 3,
  "records": [{
    "Invention Title": "Flexible OLED structure",
    "Assignee": "Example Display",
    "Inventor": "Target Inventor; A Kim",
    "Filing Date": "2024-03-02",
    "CPC": "H10K59/00; G09G3/00",
    "Publication No": "US-XXXX"
  }]
}
```

여러 핵심 인물을 한 번에 비교하려면 `POST /api/portfolio`에 `profiles` 배열을 보낸다.
호출량 보호를 위해 한 번에 최대 10명이다. 공통 IPC는 공동 프로젝트의 증명이 아니라
공개 포트폴리오의 접점이며, 독점 IPC도 입력 대상 집합 내부의 상대적 차별 신호다.

## 계산법과 해석 경계

- 변화점 강도 = IPC 42% + 제목/초록 주제어 23% + 출원인 20% + 공동발명자 15%의
  3년 전후 Jensen–Shannon divergence.
- 상승 신호 = 최근 창 빈도를 과거 창과 문서 수 기준으로 보정한 lift + 신규성 + 지지 건수.
- 최근 약 18개월은 미공개 출원이 남아 활동량이 과소 집계될 수 있다.
- 출원인은 실제 근무 조직과 다를 수 있고 권리 이전·공동출원·사업 양수의 영향을 받는다.
- 특허 건수·IPC 변화는 시장성, 신규성, FTO, 법적 안정성 또는 연구 품질을 대신하지 않는다.
- 낮은 신뢰도 변화점은 보고서 결론이 아니라 후속 검색식과 원문 검토의 시작점이다.

## API 요약

| 경로 | 용도 |
|---|---|
| `POST /api/analyze` | KIPRIS 수집 → 신원분리 → 기술 인텔리전스 |
| `POST /api/intelligence` | 외부 JSON 레코드의 범용 트렌드 분석 |
| `POST /api/portfolio` | 최대 10명 분석 및 공통/독점 기술 비교 |
| `GET /api/openalex/search` | OpenAlex 저자 후보 검색 |
| `POST /api/report` | 자기완결 HTML 보고서 |
| `POST /api/report.md` | Markdown 보고서 |

---

## 구조

```
inventor_tracker/
├── backend/
│   ├── settings.py      설정·프로필·키 로딩
│   ├── kipris.py        KIPRIS API (공동발명자 보존)
│   ├── openalex.py      OpenAlex 공식 학술 API
│   ├── scholar.py       Scholar 호환 경로 (특허/논문 분리)
│   ├── scoring.py       3층 판별
│   ├── importers.py     외부 특허 스키마 정규화
│   ├── trends.py        변화점·상승 신호·기술 구간·네트워크
│   ├── portfolio.py     다중 인물 교차 비교
│   ├── report.py        자기완결 HTML·Markdown 보고서
│   └── main.py          FastAPI
├── frontend/
│   └── index.html       Vue 3 (CDN, 빌드 불필요)
├── tests/
│   └── test_trends.py   분석·정규화·보고서 회귀 테스트
├── config.yaml
├── requirements.txt
└── run.bat
```

## 검증

```bash
python -m unittest discover -s tests -v
python -m py_compile backend/*.py
```

이 버전은 이전의 두 실험 저장소를 검토해 통합했다.

- `inventor-tracker`: 기간형 소속 이력, 공동발명자 전파, IPC 감점 기반 3층 신원분리
- `google_scholar_kipris_portfolio`: 다중 프로필 배치, HTML/Markdown 이중 보고서,
  데이터 수집기 교체 가능한 표준 레코드 발상

현재 구현은 첫 저장소의 더 강한 신원분리와 웹 UI를 기준으로 두 번째 저장소의 범용성을 흡수했다.
