"""
yt-dlp로 YouTube 영상 설명을 보조 수집한다.
rss_items.json에서 YouTube 항목 중 description < 50자인 것만 대상.
rss_items.json을 인플레이스 업데이트한다.
"""
import argparse
import json
import logging
import subprocess
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger(__name__)

MIN_DESC = 50


def fetch_desc(url: str) -> str | None:
    try:
        r = subprocess.run(
            ["yt-dlp", "--skip-download", "--print", "description", "--no-warnings", "--quiet", url],
            capture_output=True, text=True, timeout=30, encoding="utf-8",
        )
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()[:1000]
    except FileNotFoundError:
        log.error("yt-dlp 미설치. pip install yt-dlp")
    except Exception as e:
        log.warning(f"yt-dlp 오류 ({url}): {e}")
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--infile", required=True, help="rss_items.json 경로")
    args = ap.parse_args()

    path = Path(args.infile)
    data = json.loads(path.read_text(encoding="utf-8"))
    updated = 0

    for item in data.get("items", []):
        if item.get("source_type") != "youtube":
            continue
        if len(item.get("description", "")) >= MIN_DESC:
            continue
        url = item.get("url", "")
        if not url:
            continue
        log.info(f"  yt-dlp: {item.get('title', url)[:60]}")
        desc = fetch_desc(url)
        if desc:
            item["description"] = desc
            updated += 1

    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info(f"yt-dlp 완료: {updated}건 업데이트")


if __name__ == "__main__":
    main()
