# SKILL.md — 재사용 기술 패턴

이 프로젝트에서 확보한, 다음 프로젝트에 그대로 쓸 수 있는 지식.
2026-08-09 실측 기준.

---

## 1. KIPRIS Plus Open API 정확한 스펙

문서만 보고는 못 맞춘다. 실제로 통과한 조합은 아래 하나뿐이다.

```
URL   http://plus.kipris.or.kr/kipo-api/kipi/patUtiModInfoSearchSevice/getAdvancedSearch
인증  accessKey=<REST AccessKey>
```

| 항목 | 값 | 흔한 오답 |
|---|---|---|
| 서비스명 | `patUtiModInfoSearchSevice` | `patUtiliInfoSearchSevice` |
| 경로 | `/kipo-api/kipi/` | `/openapi/rest/` (구버전) |
| 인증 파라미터 | `accessKey` | `ServiceKey` |
| 발명자 필드 | `inventor` (단수) | `inventors` |
| 페이징 | `numOfRows`, `pageNo` | `docsStart`, `docsCount` |

**빈 값 파라미터는 반드시 제거한다.** `lastvalue=` 처럼 값이 빈 채로 보내면
`[10] INVALID_REQUEST_PARAMETER_ERROR` 가 난다.

### 응답 필드는 PascalCase

요청은 camelCase인데 **응답은 PascalCase**다. 이 비대칭 때문에 호출이 성공해도
전부 빈 문자열로 파싱되는 함정이 있다.

```
InventionName                            발명의 명칭
Applicant                                출원인
ApplicationNumber / ApplicationDate      출원번호 / 출원일
RegistrationStatus / RegistrationNumber  등록상태 / 등록번호
InternationalpatentclassificationNumber  IPC        ← 철자 주의
Abstract                                 요약
```

### 오류코드 해석

| 코드 | 표면 의미 | 실제 원인 |
|---|---|---|
| `[31] DEADLINE_HAS_EXPIRED` | 기간 만료 | **서비스 이용기간 만료가 맞다.** 키 재발급이 아니라 **서비스 재신청**이 필요 |
| `[10] INVALID_REQUEST_PARAMETER` | 파라미터 오류 | 인증은 통과. 파라미터명·빈값 문제 |
| `code400.jsp` HTML 반환 | — | 엔드포인트 경로 자체가 잘못됨 |

> `[31]` 은 인증 파라미터를 틀리게 보내도 나타난다. 두 오류를 함께 보고 판단할 것.

### 서비스 신청 (가장 중요)

키가 있어도 **서비스별 신청·승인**이 없으면 호출이 안 된다.

```
plus.kipris.or.kr → 데이터 신청 → Open API
  → "특허·실용 공개·등록공보"   (월 1,000회 무료, 0원)
```

- **Bulk Data 와 혼동 금지.** 이름이 비슷하지만 Bulk 는 수백만원짜리 별도 상품이다.
  장바구니에서 `API(n개)` 탭과 `BULK(n개)` 탭을 반드시 확인하고, **최종 수수료 0원**을 보고 신청한다.
- 승인은 영업일 1~3일.
- 만료 여부는 **마이페이지 → 서비스 구매내역 → 주문번호 클릭 → 처리상태** 에서 확인.

---

## 2. 동명이인 판별 — 3층 스코어링

이름 검색만으로는 못 쓴다. 실측에서 이준배는 **252건 중 본인이 85건(34%)** 이었다.

| Layer | 신호 | 점수 |
|---|---|---|
| 2 | 공동발명자 2명 이상 겹침 | **+4** |
| 1 | 소속 이력 기간 일치 | **+3** |
| 2 | 공동발명자 1명 겹침 | +2 |
| 3 | IPC 주력 분야 | +2 |
| 3 | IPC 인접 분야 | +1 |
| — | 연구 키워드 (최대 +2) | +1 |
| 3 | **IPC 무관 / 제외 목록** | **−2** |

`≥5` 확정 · `2~4` 확인 필요 · `<2` 배제

### Layer 1 — 소속은 "리스트"가 아니라 "기간이 붙은 이력"

사람은 이직·분사·매각으로 소속이 바뀐다. 단일 소속명으로 필터하면 본인 특허가 대량 탈락한다.

```
최낙초: 삼성전자(55) → 분사 → 삼성디스플레이(34) → LCD매각 → TCL(1)
        "삼성디스플레이"로만 필터 시 56건 탈락 (재현율 38%)

이준배: 아모레퍼시픽(2004~2006) → 식약청(2007~2008) → 코스맥스(2009~)
```

`inherited: true` 플래그로 **사업 양수에 따른 권리 이전**을 기간 무관 인정한다.

> **출원 공백 구간은 정상이다.** 식약청 재직기에는 출원이 0건이다.
> 공백을 "누락"으로 보고 검색을 넓히면 오히려 동명이인이 유입된다
> (실제로 그 구간 3건은 전부 타인이었다).

### Layer 2 — 공동발명자 네트워크가 가장 강한 신호

소속은 바뀌어도 **같이 일한 동료는 따라간다.** 반대로 동명이인은 동료 집합이 겹치지 않는다.
실측에서 코스맥스 88건과 삼성SDI 32건의 공동발명자 교집합은 **0명**이었다.

```
시드 확보 → 동료 집합 구축 → 미판정 건과 교집합 측정 → 확정분의 동료를 집합에 추가 → 수렴까지 반복
```

시드는 `seed_applications` 로 명시하거나, 없으면 소속+기간이 정확히 일치하는 건을 자동 선정한다.

### Layer 3 — IPC 감점이 핵심

가점만으로는 동명이인이 안 걸러진다. **무관한 IPC 에 −2를 주는 것**이 결정적이다.
이준배 실측에서 `IPC=[A61K]` 필터 하나로 77건이 **오염 0건**으로 분리됐다.

---

## 3. 함정 — 조기 return 버그

```python
# 틀림: 첫 매칭에서 return
for aff in affiliations:
    if aff.matches(applicant):
        return 3 if aff.covers(date) else 1

# 맞음: 전부 평가해 최고점
best = 0
for aff in affiliations:
    if aff.matches(applicant):
        best = max(best, 3 if aff.covers(date) else 1)
```

소속명이 부분 문자열로 겹치면(**삼성전자 / 삼성디스플레이**, LG전자 / LG디스플레이)
먼저 걸린 쪽의 기간 불일치 때문에 실제로 맞는 소속을 놓친다.
증상은 "현재 소속 특허가 전부 확인 필요로 밀림" 이라 원인 파악이 어렵다.

---

## 4. Google Scholar — 특허/논문 분리 필수

Scholar 프로필에는 **US Patent 가 논문과 섞여 등록**된다.
최낙초는 등록 문헌 100여 건 중 실제 저널·학회 논문이 **8건**뿐이었다.
분리하지 않으면 논문 수가 10배 이상 부풀려진다.

```python
PATENT_HINTS = ("us patent", "patent app", "특허", "patents.google.com")
is_patent = any(h in f"{venue} {url}".lower() for h in PATENT_HINTS)
```

`scholarly` 는 차단이 잦다. **프로필 ID 를 알면 직접 파싱이 훨씬 안정적**이다.

```
https://scholar.google.com/citations?hl=ko&user=<ID>&view_op=list_works&pagesize=100
지표: #gsc_rsb_st td  /  문헌: #gsc_a_b .gsc_a_tr
```

---

## 5. 자기완결 HTML 리포트 — SVG 인라인

matplotlib base64 PNG 대신 **SVG 문자열을 직접 생성**한다. 약 9배 경량.
차트 5개 + 테이블 3개 포함 리포트가 **23KB** 로 나온다.

```python
f'<rect x="{x}" y="{y}" width="{w}" height="17" rx="3" fill="{color}"/>'
f'<text ...>{label}<title>{full_name}</title></text>'   # title로 툴팁
```

- 외부 script/link 참조 0건 → 파일 하나만 있으면 어디서든 열림
- `@media print` 로 인쇄 시 라이트 테마 전환
- 다운로드: FastAPI `Response` + `Content-Disposition: attachment; filename*=UTF-8''<quoted>`
  (한글 파일명은 `urllib.parse.quote` 필수)

---

## 6. 환경 함정

| 증상 | 원인 | 해결 |
|---|---|---|
| `maturin`/`pydantic-core` 빌드 실패 | 버전 핀이 최신 Python용 wheel 과 불일치 → Rust 소스 빌드 | `requirements.txt` 에서 **버전 고정하지 않기** |
| `Activate.ps1` 실행 거부 | PowerShell ExecutionPolicy | 활성화 없이 `.\.venv\Scripts\python.exe -m ...` 직접 호출 |
| 샌드박스에서 API 호출 불가 | scholar.google.com, plus.kipris.or.kr 차단 | 로직은 오프라인 픽스처로 검증, 실호출은 로컬 PC |

**키 관리**: `.env` 에만 두고 `.gitignore` 로 차단.
로딩 우선순위는 `환경변수 → .env → config.yaml의 key_file`.
채팅·로그·커밋 어디에도 값이 남지 않게 한다.

---

## 7. 다음 확장 방향

같은 엔진으로 바로 가능한 것들.

- **경쟁사 발명자 추적** — 특허 1건 → 발명자 → 3층 판별로 전체 이력 → 출원일 정렬 = 기술 개발 히스토리.
  최낙초 IPC 궤적으로 검증됨: `G02F1`(액정) → `H10K59`(OLED) → `H10D86/G09G`(Micro LED·타일드)
- **핵심 인재 스코어링** — 출원 건수 · 등록률 · 피인용 합 · 최근 3년 비중 · IPC 다양성.
  모니터링 대상을 수천 건 → 수십 명으로 압축
- **기술 이동 감지** — 출원인이 A사 → B사로 바뀌는 시점 = 인재 이동 = 기술 이전 신호

### 미해결 과제

- **발명자 고유번호로 추적**: KIPRIS 웹 검색식에는 특허고객번호 필드가 없다.
  검색 가능한 인물 필드는 `AP`(출원인) · `IN`(발명자) · `TRH`(최종권리자) 전부 **이름 문자열**뿐이다.
  임의 발명자를 ID 로 특정하려면 상세조회 응답에 고객번호가 오는지 확인이 필요하다.
- KIPRIS 검색 응답에 공동발명자가 포함되는지 → 없으면 서지상세로 건별 보강(느림)

---

## 부록 — KIPRIS 웹 검색식

API 없이 브라우저에서 교차검증할 때 쓴다. **발명자는 `IN=`. `IV=` 는 0건이다.**

```
IN=[이준배]                                              253
IN=[이준배]*AP=[코스맥스]                                  88
IN=[이준배]*IPC=[A61K]                                    77   (오염 0)
IN=[이준배]*IPC=[A61K]*!AP=[코스맥스]                       5   (= 아모레퍼시픽)
IN=[이준배]*(IPC=[A61K]+AP=[코스맥스]+AP=[아모레퍼시픽])      93   ← 정답
```

연산자: `*` AND · `+` OR · `!` NOT · `AD=[20090101~20261231]` 기간

`결과 분류통계` 버튼이 출원인·공동발명자·IPC 분포를 한 번에 준다. 프로파일 작성에 유용하다.
