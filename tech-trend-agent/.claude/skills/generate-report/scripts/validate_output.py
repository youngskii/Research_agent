"""
analyzed/items.json 스키마를 검증한다.
검증 실패 시 exit(1).
"""
import argparse
import json
import sys
from pathlib import Path

REQUIRED = {"id", "title", "url", "source_name", "summary"}
MIN_SUMMARY = 30


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--infile", required=True, help="analyzed/items.json 경로")
    args = ap.parse_args()

    path = Path(args.infile)
    if not path.exists():
        print(f"ERROR: {path} 파일이 없습니다.")
        sys.exit(1)

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        print(f"ERROR: JSON 파싱 실패: {e}")
        sys.exit(1)

    items = data.get("items", [])
    if not isinstance(items, list) or not items:
        print("ERROR: items 배열이 비어있습니다.")
        sys.exit(1)

    errors = []
    for i, item in enumerate(items):
        missing = REQUIRED - set(item.keys())
        if missing:
            errors.append(f"items[{i}] 누락 필드: {missing}")
        summary = item.get("summary", "")
        if len(summary) < MIN_SUMMARY:
            errors.append(f"items[{i}] summary 길이 {len(summary)}자 (최소 {MIN_SUMMARY}자)")

    if errors:
        print("검증 실패:")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)

    print(f"검증 통과: {len(items)}건")


if __name__ == "__main__":
    main()
