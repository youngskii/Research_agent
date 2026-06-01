"""
seen_ids.json을 업데이트한다.

정상 모드: 이번 리포트 아이템 URL을 seen에 추가, TTL 90일 초과 항목 정리.
--rerun 모드: last_run_ids를 seen에서 제거, last_run_at을 prev_run_at으로 복원.
"""
import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

TTL_DAYS = 90


def load(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def save(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--statefile", required=True, help="state/seen_ids.json 경로")
    ap.add_argument("--infile", default="", help="analyzed/items.json (정상 모드)")
    ap.add_argument("--rerun", action="store_true", help="마지막 실행 롤백 모드")
    args = ap.parse_args()

    state_path = Path(args.statefile)
    state = load(state_path)
    seen: dict[str, str] = state.get("seen", {})
    now = datetime.now(timezone.utc)

    if args.rerun:
        # 롤백: last_run_ids를 seen에서 제거
        last_ids: list[str] = state.get("last_run_ids", [])
        for url in last_ids:
            seen.pop(url, None)
        state["last_run_at"] = state.get("prev_run_at", "")
        state["prev_run_at"] = ""
        state["last_run_ids"] = []
        state["seen"] = seen
        save(state_path, state)
        print(f"--rerun 완료: {len(last_ids)}건 롤백, last_run_at → {state['last_run_at'] or '(없음)'}")
        return

    # 정상 모드: items.json에서 URL 추출
    if not args.infile:
        print("ERROR: --infile 필요 (정상 모드)")
        return

    items_path = Path(args.infile)
    if not items_path.exists():
        print(f"ERROR: {items_path} 없음")
        return

    items = json.loads(items_path.read_text(encoding="utf-8")).get("items", [])
    new_urls = [item["url"] for item in items if item.get("url") and item.get("analysis_status") != "failed"]

    # seen에 추가
    ts = now.isoformat()
    for url in new_urls:
        seen[url] = ts

    # TTL 90일 초과 항목 정리
    cutoff = now - timedelta(days=TTL_DAYS)
    before = len(seen)
    seen = {
        url: added_at
        for url, added_at in seen.items()
        if _parse_dt(added_at) and _parse_dt(added_at) >= cutoff
    }
    pruned = before - len(seen)

    # 상태 업데이트
    state["prev_run_at"] = state.get("last_run_at", "")
    state["last_run_at"] = ts
    state["last_run_ids"] = new_urls
    state["seen"] = seen

    save(state_path, state)
    print(f"seen state 업데이트: +{len(new_urls)}건 추가, -{pruned}건 TTL 정리, 총 {len(seen)}건")


def _parse_dt(iso: str) -> datetime | None:
    try:
        dt = datetime.fromisoformat(iso)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


if __name__ == "__main__":
    main()
