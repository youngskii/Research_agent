# generate-report 스킬

요약 완료된 JSON → HTML 렌더링 → 브라우저 오픈 → seen state 업데이트.
LLM 판단 없음.

## 실행 순서

```bash
# 1. 스키마 검증
python .claude/skills/generate-report/scripts/validate_output.py \
  --infile output/YYYYMMDD/analyzed/items.json

# 2. HTML 렌더링 + 브라우저 오픈
python .claude/skills/generate-report/scripts/render_report.py \
  --infile output/YYYYMMDD/analyzed/items.json \
  --outfile output/YYYYMMDD/report.html \
  --config config/sources.yaml \
  --lookback-from <sources.json의 lookback_from>

# 3. seen state 업데이트
python .claude/skills/generate-report/scripts/update_seen_state.py \
  --statefile state/seen_ids.json \
  --infile output/YYYYMMDD/analyzed/items.json
```

## 스크립트 역할

| 파일 | 역할 |
|------|------|
| `validate_output.py` | items.json 필수 필드 + summary 30자 이상 검증 |
| `render_report.py` | HTML 렌더링(priority 순 소스 정렬) + os.startfile 브라우저 오픈 |
| `update_seen_state.py` | seen_ids.json 업데이트 (TTL 90일 정리 포함) |

## --rerun 모드

마지막 실행을 롤백할 때:
```bash
python .claude/skills/generate-report/scripts/update_seen_state.py \
  --statefile state/seen_ids.json \
  --rerun
```
이후 Step 1(fetch)부터 재실행.

## seen_ids.json 구조

```json
{
  "last_run_at": "ISO 8601",
  "prev_run_at": "ISO 8601 (--rerun 복원용)",
  "last_run_ids": ["url1", "url2"],
  "seen": {
    "https://example.com/article": "2026-06-01T09:00:00+00:00"
  }
}
```

## 오류 처리

| 상황 | 처리 |
|------|------|
| 검증 실패 | exit(1) → 렌더링 중단 |
| 렌더링 실패 | exit(1) |
| 브라우저 오픈 실패 | 경고 출력 후 seen state 정상 업데이트 |
