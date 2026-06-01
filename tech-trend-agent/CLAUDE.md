# 기술 동향 리서치 에이전트

테크 산업/비즈니스 소스를 모니터링하여 **소스별 새 콘텐츠 목록과 요약**을 담은 HTML 리포트를 생성한다.

- 도메인: 테크 산업 / 비즈니스
- 소스: `config/sources.yaml` (최대 10개, 사용자 직접 관리)
- 실행: 수동 (필요할 때 Claude Code에서 직접)
- 출력: `output/YYYYMMDD/report.html` (브라우저 자동 오픈)

---

## 실행 방법

사용자가 "리포트 만들어줘", "기술 동향 조사해줘" 등을 요청하면 아래 순서대로 실행한다.

### --rerun 모드
사용자 요청에 "--rerun"이 포함되어 있으면, Step 1 전에 먼저 seen state를 롤백한다:

```
python .claude/skills/generate-report/scripts/update_seen_state.py \
  --statefile state/seen_ids.json \
  --rerun
```

이후 Step 1부터 정상 진행. 이전 리포트 아이템이 "새것"으로 다시 등장한다.

---

### Step 1. 소스 데이터 수집

오늘 날짜를 `YYYYMMDD` 형식으로 결정한다 (예: 20260601).

```
python .claude/skills/fetch-sources/scripts/fetch_rss.py \
  --config config/sources.yaml \
  --outdir output/YYYYMMDD/raw

python .claude/skills/fetch-sources/scripts/scrape_web.py \
  --config config/sources.yaml \
  --outdir output/YYYYMMDD/raw
```

- 소스별 수집 건수가 터미널에 출력된다.
- 개별 소스 실패는 조용히 스킵한다.
- 모든 소스가 실패하면 에스컬레이션(중단).

**yt-dlp 보조 (선택):** `sources.yaml`에서 `fetch_description: true`인 YouTube 채널이 있으면:
```
python .claude/skills/fetch-sources/scripts/fetch_yt_meta.py \
  --infile output/YYYYMMDD/raw/rss_items.json
```

---

### Step 2. seen 필터링 + 통합

```
python .claude/skills/fetch-sources/scripts/filter_items.py \
  --indir output/YYYYMMDD/raw \
  --config config/sources.yaml \
  --outdir output/YYYYMMDD/raw \
  --statedir state
```

- 새 아이템 0건이면 스크립트가 "새 콘텐츠가 없습니다" 메시지를 출력하고 exit(0)으로 종료된다.
- 이 경우 Step 3-4를 실행하지 않고 작업을 종료한다.
- 성공 시 `output/YYYYMMDD/raw/sources.json`이 생성된다.

---

### Step 3. 소스별 요약 생성 (LLM이 직접 수행)

`output/YYYYMMDD/raw/sources.json`을 읽는다.

각 아이템에 대해 아래 형식으로 요약을 작성한다:
- `summary`: 제목 + description 기반 2-3문장. **제목을 그대로 반복하지 않는다.**
- `analysis_status`: `"success"` 또는 `"failed"`

**요약 작성 원칙:**
- 제목과 설명(description)이 모두 있으면 둘을 종합해서 작성
- 설명이 없거나 50자 미만이면 제목만으로 요약 (추측 금지)
- 요약이 30자 미만이거나 제목을 단순 반복하면 자기 검증 실패 → 1회 재작성
- 재작성 후에도 실패하면 `analysis_status: "failed"`로 표시하고 스킵

완성된 items 배열을 아래 형식으로 `output/YYYYMMDD/analyzed/items.json`에 저장한다:

```json
{
  "generated_at": "ISO 8601 타임스탬프",
  "items": [
    {
      "id": "아이템 ID (sources.json에서 가져옴)",
      "source_name": "소스 이름",
      "title": "제목",
      "url": "원본 URL",
      "published_at": "ISO 8601 또는 빈 문자열",
      "summary": "핵심 내용 2-3문장",
      "analysis_status": "success"
    }
  ]
}
```

전체 아이템 요약에 실패하면 에스컬레이션.

---

### Step 4. 리포트 렌더링 + 마무리

**4-1. 검증:**
```
python .claude/skills/generate-report/scripts/validate_output.py \
  --infile output/YYYYMMDD/analyzed/items.json
```
검증 실패 시 에스컬레이션.

**4-2. HTML 렌더링 + 브라우저 오픈:**
```
python .claude/skills/generate-report/scripts/render_report.py \
  --infile output/YYYYMMDD/analyzed/items.json \
  --outfile output/YYYYMMDD/report.html \
  --config config/sources.yaml \
  --lookback-from <sources.json의 lookback_from 값>
```

**4-3. seen state 업데이트:**
```
python .claude/skills/generate-report/scripts/update_seen_state.py \
  --statefile state/seen_ids.json \
  --infile output/YYYYMMDD/analyzed/items.json
```

---

## 실패 처리 규칙

| 상황 | 처리 |
|------|------|
| 개별 소스 fetch 실패 | 조용히 스킵 → 계속 진행 |
| 모든 소스 실패 | 에스컬레이션 (중단, 오류 출력) |
| 새 아이템 0건 | "새 콘텐츠 없음" 출력 후 정상 종료 |
| 개별 아이템 요약 실패 | 1회 재시도 → 실패 시 analysis_status: failed |
| 전체 요약 실패 | 에스컬레이션 |
| 검증 실패 | 에스컬레이션 |
| 렌더링 실패 | 에스컬레이션 |
| 브라우저 오픈 실패 | 경고 출력 후 seen state는 정상 업데이트 |

---

## 출력 경로 규칙

```
output/YYYYMMDD/
├── raw/
│   ├── rss_items.json    # Step 1: RSS/YouTube 수집 원본
│   ├── web_items.json    # Step 1: 스크래핑 수집 원본
│   └── sources.json      # Step 2: seen 필터링 완료된 새 아이템
├── analyzed/
│   └── items.json        # Step 3: 요약 완료
└── report.html           # Step 4: 최종 리포트

state/
└── seen_ids.json         # Step 4 완료 후 업데이트 (영구 유지)
```

각 단계는 독립 재실행 가능하다. 예: Step 3만 재실행 → sources.json 있는 상태에서 items.json만 재작성.
