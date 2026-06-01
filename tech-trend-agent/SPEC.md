# 기술 동향 조사 에이전트 시스템 통합 설계서

> 이 문서는 Claude Code에서 구체적인 구현을 할 때 참조하는 계획서다.
> CLAUDE.md, SKILL.md, 스크립트 파일의 **상세 내용은 구현 시 작성**한다.

---

## 변경 이력

| 버전 | 주요 변경 |
|------|-----------|
| v1 | 최초 작성 |
| v2 | seen state 도입, 크로스소스 토픽 제거, 동적 수집 창, 브라우저 자동 오픈, 0건 시 리포트 미생성 |

---

## 1. 작업 컨텍스트 문서

### 1.1 배경 및 목적

| 항목 | 내용 |
|------|------|
| 배경 | 테크 산업/비즈니스 동향은 빠르게 변화하며 다양한 소스에 분산되어 있음. 수동 모니터링은 비효율적이고 누락 위험이 있음. |
| 목적 | 지정된 유튜브 채널 및 기술 사이트를 자동 수집하여, **소스별 새 콘텐츠 목록과 요약**을 담은 리포트를 생성한다. |
| 핵심 가치 | "각 소스에서 지난번 이후 무엇이 새로 올라왔는가"를 빠르게 파악. 이미 본 것은 다시 보지 않음. |
| 범위 | 테크 산업/비즈니스 도메인. YouTube 채널 + 기술 사이트 합산 10개 이하. |

### 1.2 입출력 정의

**입력**

```
config/sources.yaml   # 소스 목록 + 실행 파라미터
state/seen_ids.json   # 이전 실행 seen 기록 (자동 관리, 없으면 첫 실행으로 간주)
```

**출력**

```
output/YYYYMMDD/
├── raw/
│   └── sources.json      # seen 필터링 완료된 새 아이템
├── analyzed/
│   └── items.json        # 아이템별 요약 완료
└── report.html           # 최종 리포트 (새 아이템 0건이면 미생성)

state/
└── seen_ids.json         # 리포트 생성 완료 후 업데이트
```

### 1.3 제약조건

| 제약 | 내용 |
|------|------|
| YouTube 접근 | RSS 피드 전용 (`youtube.com/feeds/videos.xml?channel_id=...`). YouTube Data API 미사용. |
| yt-dlp 보조 | RSS 설명이 부족할 때 선택적으로 실행. 기본 경로 아님. |
| 소스 목록 | 사용자가 `sources.yaml`에 직접 등록/관리. 에이전트가 자동 발굴하지 않음. |
| 실행 방식 | 수동 실행 전용. 자동 스케줄링 없음. |
| 출력 위치 | 항상 `output/YYYYMMDD/` 로컬 파일. 외부 전송 없음. |
| 네트워크 | 공개 RSS/웹 스크래핑만 허용. 로그인 필요 페이지 없음. |
| 실패 소스 | fetch 실패한 소스는 조용히 제외. 리포트에 표시하지 않음. |

### 1.4 용어 정의

| 용어 | 정의 |
|------|------|
| **소스(Source)** | 모니터링 대상 1개 단위. YouTube 채널 1개 또는 사이트 1개. `sources.yaml`에 등록. |
| **아이템(Item)** | 소스에서 수집된 개별 콘텐츠 1건 (영상 1편 또는 기사 1건). |
| **새 아이템** | 이전 실행의 리포트에 한 번도 등장하지 않은 아이템. seen state에 URL이 없는 것. |
| **요약(Summary)** | 아이템의 핵심 내용을 2-3문장으로 정리한 텍스트. LLM이 생성. |
| **리포트(Report)** | 새 아이템과 요약을 담은 HTML 파일. 새 아이템이 0건이면 생성하지 않음. |
| **seen state** | 이전 실행에서 리포트에 등장한 아이템 URL 목록. `state/seen_ids.json`에 영구 저장. |
| **수집 창** | 이전 실행 시각부터 현재까지의 기간. 동적으로 산출. 최대 30일 캡. 첫 실행 기본값 7일. |

---

## 2. 워크플로우 정의

### 2.1 전체 흐름

```
[CLAUDE.md 오케스트레이터]
        │
        ▼
Step 1: 소스 데이터 수집  ──────────────────── 스크립트
  └─ RSS fetch (YouTube + RSS 사이트)
  └─ 웹 스크래핑 (scrape 타입 사이트)
  └─ (선택) yt-dlp 보조 수집
        │
        ▼
Step 2: seen 필터링 + 통합  ─────────────────── 스크립트
  └─ 수집 창(이전 실행 이후) 이내 항목 추출
  └─ seen state 대조 → 새 아이템만 남김
  └─ 소스당 최대 N개 제한 (새 아이템 기준)
  └─ raw/sources.json 저장
  └─ 새 아이템 0건이면 → 터미널 메시지 출력 후 종료 (리포트 미생성)
        │
        ▼
Step 3: 소스별 요약 생성  ──────────────────── LLM 판단
  └─ 각 아이템: 제목 + 설명 → 2-3문장 요약
  └─ analyzed/items.json 저장
        │
        ▼
Step 4: 리포트 렌더링 + 마무리  ────────────── 스크립트
  └─ validate_output.py → items.json 검증
  └─ render_report.py → report.html 생성
  └─ 브라우저 자동 오픈 (os.startfile)
  └─ seen_ids.json 업데이트 (새 아이템 URL 추가, 90일 초과 항목 정리)
```

### 2.2 LLM 판단 vs 스크립트 처리

| LLM이 직접 수행 | 스크립트로 처리 |
|----------------|---------------|
| 아이템 핵심 내용 2-3문장 요약 | RSS XML / HTML 파싱 및 fetch |
| 요약 품질 자기 검증 | seen state 대조 및 필터링 |
| | 날짜 필터링, 중복 제거 |
| | 파일 I/O, JSON 직렬화 |
| | HTML 리포트 렌더링 |
| | 브라우저 오픈, seen state 업데이트 |

---

### Step 1. 소스 데이터 수집

**처리 주체**: 스크립트 (`fetch-sources` 스킬)

| 소스 유형 | 처리 방법 |
|-----------|----------|
| YouTube 채널 | `fetch_rss.py`: RSS XML 파싱 (channel_id 기반 URL), requests로 직접 fetch |
| RSS 사이트 | `fetch_rss.py`: 동일 로직 |
| 스크래핑 사이트 | `scrape_web.py`: BeautifulSoup, 사이트별 CSS 선택자 |
| yt-dlp 보조 | `fetch_yt_meta.py`: RSS 설명 50자 미만 YouTube 항목에만 선택 실행 |

**성공 기준**
- 1개 이상의 소스에서 최소 1건 수집
- 각 아이템에 `title`, `url`, `source_name` 필드 존재

**검증**: 소스별 수집 건수 터미널 출력

**실패 처리**

| 상황 | 처리 |
|------|------|
| 개별 소스 fetch 실패 | 조용히 스킵 → 계속 진행 |
| 모든 소스 실패 | 에스컬레이션 (실행 중단, 오류 출력) |
| yt-dlp 실패 | 해당 항목 RSS 정보만 유지, 무시 |

---

### Step 2. seen 필터링 + 통합

**처리 주체**: 스크립트 (`filter_items.py`)

처리 순서:
1. rss_items.json + web_items.json 통합
2. **수집 창 필터링**: `last_run_at`부터 현재까지 발행된 항목만 추출  
   - `date_unknown: true` 항목은 날짜 무관 통과 (seen state로만 필터)
   - YouTube `always_include_latest: N` 항목: 날짜 무관 최신 N개 통과
   - 첫 실행(seen_ids.json 없음): 기본 7일 lookback 적용
3. **seen state 필터링**: `state/seen_ids.json` 대조 → URL이 없는 항목만 통과
4. **URL 중복 제거**
5. **소스당 최대 항목 제한**: `max_items_per_source`를 새(unseen) 아이템 기준으로 적용
6. `raw/sources.json` 저장

**성공 기준**
- `raw/sources.json` 생성
- 필드: `title`, `url`, `source_name`, `source_type`, `published_at`

**분기**: 새 아이템 0건 → 터미널에 "새 콘텐츠 없음" 출력 후 **즉시 종료** (Step 3-4 건너뜀, 리포트 미생성, seen state 미업데이트)

**실패 처리**

| 상황 | 처리 |
|------|------|
| seen_ids.json 없음 (첫 실행) | 전체 아이템을 새것으로 간주, 기본 7일 lookback 적용 |
| 날짜 필드 없는 항목 | `date_unknown: true` 태그 후 seen state로만 판단 |

---

### Step 3. 소스별 요약 생성

**처리 주체**: LLM

`raw/sources.json`의 각 아이템에 대해:
- `summary`: 핵심 내용 2-3문장 (무엇에 관한 콘텐츠인가)
- `analysis_status`: `success` | `failed`

결과를 `analyzed/items.json`에 저장.

**판단 원칙**
- 제목 + 설명(description)을 기반으로 요약
- 설명이 없거나 부족하면 제목만으로 요약 (추측 금지)
- 요약이 지나치게 짧거나 제목을 그대로 반복하면 자기 검증 실패 → 재생성

**성공 기준**
- `items.json` 생성
- 모든 아이템에 `summary` 필드 존재, 30자 이상

**검증**

| 유형 | 기준 |
|------|------|
| 스키마 검증 | `id`, `title`, `url`, `source_name`, `summary` 필드 필수 |
| 규칙 기반 | `summary` 30자 이상 |
| LLM 자기 검증 | "요약이 제목을 단순 반복하지 않고 구체적 내용을 담고 있는가" |

**실패 처리**

| 상황 | 처리 |
|------|------|
| 개별 아이템 요약 실패 | 1회 재시도 → 실패 시 스킵 + `analysis_status: failed` |
| 자기 검증 실패 | 1회 재생성 시도 |
| 전체 요약 실패 | 에스컬레이션 |

---

### Step 4. 리포트 렌더링 + 마무리

**처리 주체**: 스크립트 (`generate-report` 스킬)

실행 순서:
1. `validate_output.py`: `items.json` 스키마 검증
2. `render_report.py`: `items.json` → `report.html` 생성
3. `os.startfile(report.html)`: 브라우저 자동 오픈
4. `update_seen_state.py`: seen_ids.json 업데이트
   - 이번 리포트 아이템 URL 추가
   - `last_run_at` 갱신, `prev_run_at` 보존 (`--rerun` 복원용)
   - `last_run_ids` 저장 (`--rerun` 복원용)
   - 90일 초과 항목 자동 정리

**`--rerun` 플래그 동작**:
- `last_run_ids`를 seen_ids에서 제거
- `last_run_at`을 `prev_run_at`으로 복원
- 이후 Step 1부터 재실행 → 이전 리포트 아이템이 "새것"으로 다시 등장

**리포트 필수 섹션**

| 순서 | 섹션 | 내용 |
|------|------|------|
| 1 | 헤더/KPI | 날짜, 총 소스 수, 총 새 아이템 수 |
| 2 | **소스별 새 콘텐츠** | 소스명 + 아이템 목록 (제목 링크 + 요약), priority 순 정렬 |
| 3 | 푸터 | 생성 시각, 수집 기간 |

**성공 기준**
- `report.html` 생성
- 섹션 2(소스별 새 콘텐츠) 존재
- 브라우저 오픈 완료 후 seen_ids.json 업데이트

**실패 처리**

| 상황 | 처리 |
|------|------|
| 검증 실패 | 에스컬레이션 (렌더링 중단) |
| 렌더링 실패 | 에스컬레이션 (실행 중단, 오류 출력) |
| 브라우저 오픈 실패 | 경고 출력 후 seen_ids.json는 정상 업데이트 (리포트는 생성됨) |

---

## 3. 구현 스펙

### 3.1 폴더 구조

```
tech-trend-agent/
├── CLAUDE.md                              # 오케스트레이터 지침
│
├── .claude/
│   ├── skills/
│   │   ├── fetch-sources/
│   │   │   ├── SKILL.md
│   │   │   ├── scripts/
│   │   │   │   ├── fetch_rss.py           # YouTube/RSS 피드 파싱
│   │   │   │   ├── scrape_web.py          # 기술 사이트 HTML 파싱
│   │   │   │   ├── fetch_yt_meta.py       # yt-dlp 보조 (선택)
│   │   │   │   └── filter_items.py        # 수집 창 필터 + seen 필터 + 통합
│   │   │   └── references/
│   │   │       └── rss_url_patterns.md
│   │   │
│   │   └── generate-report/
│   │       ├── SKILL.md
│   │       ├── scripts/
│   │       │   ├── validate_output.py     # 산출물 스키마 검증
│   │       │   ├── render_report.py       # HTML 렌더링 + 브라우저 오픈
│   │       │   └── update_seen_state.py   # seen_ids.json 업데이트 + TTL 정리
│   │       └── references/
│   │           └── report_template.html
│
├── config/
│   └── sources.yaml                       # 소스 목록 + 실행 파라미터
│
├── state/                                 # 실행 간 영구 상태 (gitignore 권장)
│   └── seen_ids.json                      # 첫 실행 시 자동 생성
│
├── output/
│   └── YYYYMMDD/                          # 날짜별 자동 생성
│
└── docs/
    └── design.md                          # 본 설계서
```

### 3.2 CLAUDE.md 핵심 섹션 목록

| 섹션 | 역할 |
|------|------|
| `# 프로젝트 개요` | 목적, 도메인, 실행 환경 |
| `# 실행 방법` | Step 1-4 순서, `--rerun` 플래그 사용법 |
| `# 요약 작성 원칙` | 요약 길이, 어조, 자기 검증 기준 |
| `# 스킬 사용 지침` | 각 스킬 트리거 조건 + 파라미터 |
| `# 실패 처리 규칙` | 스킵/재시도/에스컬레이션 판단 기준 |
| `# 출력 경로 규칙` | `output/YYYYMMDD/` 및 `state/` 구조 |

### 3.3 에이전트 구조

**단일 에이전트** (서브에이전트 불필요)

- 소스 10개 이하의 소규모 워크플로우
- `CLAUDE.md`가 오케스트레이터 역할
- LLM 판단(Step 3)은 CLAUDE.md 지침에 따라 직접 수행
- 스킬은 결정론적 스크립트 처리에만 사용
- `.claude/agents/` 폴더 미사용

### 3.4 스킬 정의

#### `fetch-sources` 스킬

| 항목 | 내용 |
|------|------|
| **역할** | 소스 데이터 수집 → seen 필터링 → 새 아이템만 추출 |
| **트리거** | "소스 수집", "새 콘텐츠 가져오기", Step 1-2 실행 지시 |
| **입력** | `config/sources.yaml`, `state/seen_ids.json` |
| **출력** | `output/YYYYMMDD/raw/sources.json` (새 아이템만) |
| **LLM 개입** | 없음 |

SKILL.md 핵심 섹션: 스킬 개요 / 실행 순서 / 스크립트 파라미터 / seen 필터링 로직 / yt-dlp 조건 / 출력 스키마

#### `generate-report` 스킬

| 항목 | 내용 |
|------|------|
| **역할** | 요약 완료된 JSON → HTML 렌더링 → 브라우저 오픈 → seen state 업데이트 |
| **트리거** | "리포트 생성", "HTML 만들기", Step 4 실행 지시 |
| **입력** | `output/YYYYMMDD/analyzed/items.json` |
| **출력** | `output/YYYYMMDD/report.html`, `state/seen_ids.json` (업데이트) |
| **LLM 개입** | 없음 |

SKILL.md 핵심 섹션: 스킬 개요 / 실행 순서 / 템플릿 구조 / seen state 업데이트 로직 / `--rerun` 동작 / 오류 처리

### 3.5 스크립트 파일 목록

| 파일 | 위치 | 역할 |
|------|------|------|
| `fetch_rss.py` | `fetch-sources/scripts/` | YouTube RSS XML + RSS 사이트 파싱. requests로 직접 fetch 후 feedparser 파싱. |
| `scrape_web.py` | `fetch-sources/scripts/` | scrape 타입 사이트 HTML 파싱. BeautifulSoup. 사이트별 CSS 선택자 사용. |
| `fetch_yt_meta.py` | `fetch-sources/scripts/` | yt-dlp로 영상 설명 보조 수집. RSS 설명 50자 미만 YouTube 항목에만 실행. |
| `filter_items.py` | `fetch-sources/scripts/` | 통합 → 수집 창 필터 → seen 필터 → 중복 제거 → max_items_per_source 적용 → sources.json 저장. |
| `validate_output.py` | `generate-report/scripts/` | items.json 스키마 검증 (필수 필드, summary 길이). |
| `render_report.py` | `generate-report/scripts/` | items.json 읽어 HTML 렌더링 후 report.html 저장 + 브라우저 오픈. |
| `update_seen_state.py` | `generate-report/scripts/` | seen_ids.json에 이번 리포트 URL 추가, last_run_at 갱신, 90일 TTL 정리. |

### 3.6 주요 산출물 파일 형식

#### `raw/sources.json` — seen 필터링 완료된 새 아이템

```json
{
  "collected_at": "ISO 8601",
  "lookback_from": "ISO 8601 (이전 last_run_at 또는 7일 전)",
  "new_items_count": 8,
  "items": [
    {
      "id": "고유 ID",
      "source_name": "소스 이름",
      "source_type": "youtube | rss | scrape",
      "title": "제목",
      "url": "원본 URL",
      "published_at": "ISO 8601",
      "description": "설명 (없으면 빈 문자열)",
      "date_unknown": false
    }
  ]
}
```

#### `analyzed/items.json` — 요약 완료

```json
{
  "generated_at": "ISO 8601",
  "items": [
    {
      "id": "고유 ID",
      "source_name": "소스 이름",
      "title": "제목",
      "url": "원본 URL",
      "published_at": "ISO 8601",
      "summary": "핵심 내용 2-3문장",
      "analysis_status": "success | failed"
    }
  ]
}
```

#### `state/seen_ids.json` — 영구 seen 상태

```json
{
  "last_run_at": "ISO 8601",
  "prev_run_at": "ISO 8601 (--rerun 복원용)",
  "last_run_ids": ["url1", "url2"],
  "seen": {
    "https://example.com/article-1": "2026-06-01T09:00:00Z",
    "https://youtube.com/watch?v=abc": "2026-05-28T14:00:00Z"
  }
}
```

### 3.7 `config/sources.yaml` 구조

```yaml
settings:
  max_lookback_hours: 720     # 수집 창 최대값 (30일). 실제 창 = min(이전 실행 이후, 이 값)
  max_items_per_source: 5     # 소스당 최대 새 아이템 수 (seen 필터링 후 기준)
  output_dir: output
  state_dir: state

youtube_channels:
  - name: "채널명"
    channel_id: "UCxxxxxxxxxxxx"
    rss_url: "https://www.youtube.com/feeds/videos.xml?channel_id=UCxxxxxxxxxxxx"
    priority: high
    fetch_description: false      # yt-dlp 보조 사용 여부
    always_include_latest: 3      # seen 이전이라도 최신 N개는 수집 (첫 실행 시 유용)

websites:
  - name: "사이트명 (RSS)"
    url: "https://example.com/feed"
    type: rss
    priority: high

  - name: "사이트명 (스크래핑)"
    url: "https://example.com/latest"
    type: scrape
    priority: medium
    scrape_selector: ".article-card"
    title_selector: "h2 a"
    link_selector: "h2 a"
    desc_selector: "p.summary"
    max_items: 10
```

### 3.8 데이터 전달 패턴

```
[fetch_rss.py + scrape_web.py]
         │
         ▼ raw/rss_items.json + raw/web_items.json
[filter_items.py]  ← state/seen_ids.json 참조
         │
         ├─ 새 아이템 0건 → 터미널 출력 후 종료
         │
         ▼ raw/sources.json (새 아이템만)
[LLM — 아이템별 요약 생성]
         │
         ▼ analyzed/items.json
[validate_output.py → render_report.py]
         │
         ▼ output/YYYYMMDD/report.html + 브라우저 오픈
[update_seen_state.py]  → state/seen_ids.json 업데이트
```

**원칙**: 모든 단계 간 데이터는 파일(JSON) 경유. 각 단계는 독립 재실행 가능. seen state 업데이트는 항상 마지막에 수행.

---

## 4. 검증 계획

### 4.1 단계별 검증 요약

| 단계 | 검증 유형 | 성공 기준 |
|------|-----------|-----------|
| Step 1 수집 | 규칙 기반 | 1건 이상 수집, 소스별 건수 터미널 출력 |
| Step 2 필터링 | 스키마 | `sources.json` 생성, 필수 필드 존재. 0건이면 정상 종료. |
| Step 3 요약 | 스키마 + LLM 자기 검증 | `summary` 30자 이상, 제목 반복 아님 |
| Step 4 렌더링 | 파일 존재 + seen 업데이트 | `report.html` 생성, 브라우저 오픈, seen_ids.json 갱신 |

### 4.2 엔드투엔드 검증 순서

1. `sources.yaml`에 실제 소스 2-3개로 최소 구성
2. Claude Code에서 "기술 동향 리포트 만들어줘" 한 문장으로 실행
3. `raw/sources.json`의 새 아이템 수 확인
4. `analyzed/items.json`의 `summary` 품질 육안 검토
5. `report.html`이 브라우저에서 자동으로 열리는지 확인
6. `state/seen_ids.json`에 아이템 URL이 기록됐는지 확인
7. 즉시 재실행 → "새 콘텐츠 없음" 메시지 출력 후 종료 확인
8. `--rerun` 플래그로 재실행 → 동일 리포트 재생성 확인

---

## 5. 미결 사항 (구현 시 결정)

| 항목 | 내용 |
|------|------|
| 실제 소스 목록 | `sources.yaml` 작성 시 사용자가 직접 채널명/URL 입력 |
| `scrape_web.py` CSS 선택자 | 스크래핑 사이트별 HTML 구조 분석 후 결정 |
| HTML 리포트 디자인 | 구현 시 레이아웃/색상 결정 |
| Python 의존성 | `feedparser`, `requests`, `beautifulsoup4`, `pyyaml`, `jinja2`, `yt-dlp` |
| `state/` gitignore 여부 | seen state는 개인 사용 데이터이므로 gitignore 권장 |
