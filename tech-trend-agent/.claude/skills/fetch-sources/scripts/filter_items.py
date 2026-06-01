"""
수집된 아이템을 통합하고 seen 필터링 + 날짜 필터링을 수행한다.

처리 순서:
  1. rss_items.json + web_items.json 통합
  2. 수집 창 필터 (last_run_at 이후 or 첫 실행 7일 기본값, max cap)
     - always_include_latest 항목은 날짜 무관 최신 N개 통과
     - date_unknown 항목은 날짜 무관 통과
  3. seen state 필터 (URL이 seen_ids.json에 없는 것만)
  4. URL 중복 제거
  5. 소스당 max_items_per_source 적용 (새 아이템 기준)
  6. 새 아이템 0건이면 메시지 출력 후 exit(0)
  7. raw/sources.json 저장

출력: <outdir>/sources.json
"""
import argparse
import json
import logging
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger(__name__)

DEFAULT_LOOKBACK_HOURS = 168   # 첫 실행 기본값 7일
SEEN_TTL_DAYS = 90


def load_config(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def parse_dt(iso: str) -> datetime | None:
    if not iso:
        return None
    try:
        dt = datetime.fromisoformat(iso)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--indir", required=True, help="raw/ 폴더 (rss_items.json, web_items.json)")
    ap.add_argument("--config", required=True)
    ap.add_argument("--outdir", required=True, help="raw/ 폴더 (sources.json 저장)")
    ap.add_argument("--statedir", default="state")
    args = ap.parse_args()

    cfg = load_config(args.config)
    settings = cfg.get("settings", {})
    max_lookback_hours = settings.get("max_lookback_hours", 720)
    max_per_source = settings.get("max_items_per_source", 5)

    indir = Path(args.indir)
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    state_path = Path(args.statedir) / "seen_ids.json"

    # seen state 로드
    seen_data = load_json(state_path)
    seen_urls: set[str] = set(seen_data.get("seen", {}).keys())
    last_run_at_str: str = seen_data.get("last_run_at", "")
    is_first_run = not last_run_at_str

    # 수집 창 계산
    now = datetime.now(timezone.utc)
    if is_first_run:
        lookback_from = now - timedelta(hours=DEFAULT_LOOKBACK_HOURS)
        log.info(f"첫 실행: 기본 {DEFAULT_LOOKBACK_HOURS}시간 lookback 적용")
    else:
        last_run_dt = parse_dt(last_run_at_str) or (now - timedelta(hours=DEFAULT_LOOKBACK_HOURS))
        cap = now - timedelta(hours=max_lookback_hours)
        lookback_from = max(last_run_dt, cap)
        log.info(f"수집 창: {lookback_from.strftime('%Y-%m-%d %H:%M UTC')} 이후")

    # always_include_latest 설정 (소스명 → N)
    always_latest: dict[str, int] = {}
    for ch in cfg.get("youtube_channels", []):
        n = ch.get("always_include_latest", 0)
        if n:
            always_latest[ch["name"]] = n

    # 원본 아이템 로드
    rss_data = load_json(indir / "rss_items.json")
    web_data = load_json(indir / "web_items.json")
    all_items: list[dict] = rss_data.get("items", []) + web_data.get("items", [])

    # 소스별로 그룹화 (RSS는 최신순 정렬 가정)
    from collections import defaultdict
    grouped: dict[str, list[dict]] = defaultdict(list)
    for item in all_items:
        grouped[item.get("source_name", "")].append(item)

    # 필터링 (날짜 → seen)
    candidates: list[dict] = []
    seen_urls_local: set[str] = set()   # 중복 제거용

    for source_name, items in grouped.items():
        n_latest = always_latest.get(source_name, 0)
        for i, item in enumerate(items):
            url = item.get("url", "")

            # 날짜 필터
            if n_latest and i < n_latest:
                pass   # always_include_latest: 날짜 무관 통과
            elif item.get("date_unknown"):
                pass   # 날짜 불명: seen으로만 판단
            else:
                dt = parse_dt(item.get("published_at", ""))
                if dt is None or dt < lookback_from:
                    continue

            # seen 필터
            if url and url in seen_urls:
                continue

            # 중복 URL 제거
            if url and url in seen_urls_local:
                continue
            seen_urls_local.add(url)

            candidates.append(item)

    # 소스당 max_items_per_source 적용
    source_counts: dict[str, int] = {}
    new_items: list[dict] = []
    for item in candidates:
        sn = item.get("source_name", "")
        if source_counts.get(sn, 0) < max_per_source:
            new_items.append(item)
            source_counts[sn] = source_counts.get(sn, 0) + 1

    log.info(f"전체 {len(all_items)}건 → 후보 {len(candidates)}건 → 소스 제한 후 {len(new_items)}건")
    for sn, cnt in sorted(source_counts.items()):
        log.info(f"  [{sn}] {cnt}건 (새 아이템)")

    # 0건이면 종료
    if not new_items:
        print("\n새 콘텐츠가 없습니다. 모든 소스를 이미 확인했습니다.")
        sys.exit(0)

    # sources.json 저장
    out = {
        "collected_at": now.isoformat(),
        "lookback_from": lookback_from.isoformat(),
        "new_items_count": len(new_items),
        "items": new_items,
    }
    (outdir / "sources.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    log.info(f"sources.json 저장: {len(new_items)}건")


if __name__ == "__main__":
    main()
