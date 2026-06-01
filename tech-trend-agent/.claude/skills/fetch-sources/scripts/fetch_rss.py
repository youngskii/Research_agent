"""
YouTube 채널 RSS 및 RSS 타입 사이트에서 아이템을 수집한다.
출력: <outdir>/rss_items.json
"""
import argparse
import json
import logging
import re
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import feedparser
import requests
import yaml

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
}


def load_config(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text or "").strip()


def parse_dt(entry) -> tuple[str, bool]:
    for attr in ("published_parsed", "updated_parsed"):
        t = getattr(entry, attr, None)
        if t:
            try:
                return datetime(*t[:6], tzinfo=timezone.utc).isoformat(), False
            except Exception:
                pass
    return "", True


def make_id(source_name: str, source_type: str, url: str, video_id: str = "") -> str:
    suffix = video_id if video_id else f"{hash(url) & 0xFFFFFF:06x}"
    safe = source_name.replace(" ", "_")
    return f"{source_type}_{safe}_{suffix}"


def parse_entry(entry, source_name: str, source_type: str) -> dict:
    title = getattr(entry, "title", "") or ""
    url = getattr(entry, "link", "") or ""
    published_at, date_unknown = parse_dt(entry)

    # description
    desc = ""
    if hasattr(entry, "summary"):
        desc = entry.summary or ""
    elif hasattr(entry, "content") and entry.content:
        desc = entry.content[0].get("value", "")
    desc = strip_html(desc)[:500]

    # YouTube video_id
    video_id = ""
    if "youtube.com/watch" in url:
        video_id = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("v", [""])[0]

    return {
        "id": make_id(source_name, source_type, url, video_id),
        "source_name": source_name,
        "source_type": source_type,
        "title": title,
        "url": url,
        "published_at": published_at,
        "description": desc,
        "date_unknown": date_unknown,
    }


def fetch_feed(url: str, name: str, source_type: str, timeout: int = 15) -> tuple[list, str | None]:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout)
        resp.raise_for_status()
        feed = feedparser.parse(resp.content)
        if not feed.entries:
            raise ValueError("피드 항목 0건")
        items = [parse_entry(e, name, source_type) for e in feed.entries]
        log.info(f"  [{name}] {len(items)}건")
        return items, None
    except Exception as e:
        log.warning(f"  SKIP [{name}] {e}")
        return [], str(e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--outdir", required=True)
    args = ap.parse_args()

    cfg = load_config(args.config)
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    all_items, all_errors = [], []

    for ch in cfg.get("youtube_channels", []):
        items, err = fetch_feed(ch["rss_url"], ch["name"], "youtube")
        all_items.extend(items)
        if err:
            all_errors.append({"source": ch["name"], "error": err})

    for site in cfg.get("websites", []):
        if site.get("type") == "rss":
            items, err = fetch_feed(site["url"], site["name"], "rss")
            all_items.extend(items)
            if err:
                all_errors.append({"source": site["name"], "error": err})

    (outdir / "rss_items.json").write_text(
        json.dumps({"items": all_items, "errors": all_errors}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    log.info(f"RSS 완료: {len(all_items)}건 수집, {len(all_errors)}개 소스 실패")


if __name__ == "__main__":
    main()
