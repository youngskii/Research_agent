# fetch-sources 스킬

소스 데이터 수집 → seen 필터링 → 새 아이템만 추출하는 결정론적 스크립트 스킬.
LLM 판단 없음.

## 실행 순서

```bash
# 1. RSS / YouTube 수집
python .claude/skills/fetch-sources/scripts/fetch_rss.py \
  --config config/sources.yaml --outdir output/YYYYMMDD/raw

# 2. 스크래핑 사이트 수집 (scrape 타입 소스가 있을 때만)
python .claude/skills/fetch-sources/scripts/scrape_web.py \
  --config config/sources.yaml --outdir output/YYYYMMDD/raw

# 3. yt-dlp 보조 (fetch_description: true 채널 + description 짧은 항목만)
python .claude/skills/fetch-sources/scripts/fetch_yt_meta.py \
  --infile output/YYYYMMDD/raw/rss_items.json

# 4. seen 필터링 + 통합
python .claude/skills/fetch-sources/scripts/filter_items.py \
  --indir output/YYYYMMDD/raw \
  --config config/sources.yaml \
  --outdir output/YYYYMMDD/raw \
  --statedir state
```

## 스크립트 역할

| 파일 | 역할 |
|------|------|
| `fetch_rss.py` | YouTube RSS + RSS 타입 사이트 수집 → `rss_items.json` |
| `scrape_web.py` | scrape 타입 사이트 HTML 파싱 → `web_items.json` |
| `fetch_yt_meta.py` | yt-dlp로 영상 설명 보조 수집 → `rss_items.json` 인플레이스 업데이트 |
| `filter_items.py` | 통합 → 수집 창 필터 → seen 필터 → 소스당 제한 → `sources.json` |

## yt-dlp 보조 실행 조건

아래 조건을 **모두** 만족할 때만:
1. `sources.yaml`의 해당 채널에 `fetch_description: true`
2. 항목의 `source_type == "youtube"`
3. `description` 길이 < 50자

## 출력 스키마 (`sources.json`)

```json
{
  "collected_at": "ISO 8601",
  "lookback_from": "ISO 8601",
  "new_items_count": 8,
  "items": [
    {
      "id": "source_type_name_suffix",
      "source_name": "소스 이름",
      "source_type": "youtube | rss | scrape",
      "title": "제목",
      "url": "원본 URL",
      "published_at": "ISO 8601 또는 빈 문자열",
      "description": "설명 최대 500자",
      "date_unknown": false
    }
  ]
}
```

## 오류 처리

- 개별 소스 실패 → 조용히 스킵, 계속 진행
- 모든 소스 실패 → exit(1)
- 새 아이템 0건 → "새 콘텐츠 없음" 출력 후 exit(0)
- yt-dlp 실패 → 해당 항목 RSS 정보만 유지, 무시
