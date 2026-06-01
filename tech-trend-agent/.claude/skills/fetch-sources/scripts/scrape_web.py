"""
scrape 타입 사이트에서 아이템을 수집한다.
출력: <outdir>/web_items.json
"""
import argparse
import json
import logging
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
import yaml
from bs4 import BeautifulSoup

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
}
TIMEOUT = 15


def load_config(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def scrape_site(site: dict) -> tuple[list, str | None]:
    name = site["name"]
    url = site["url"]
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        cards = soup.select(site.get("scrape_selector", "article"))
        if not cards:
            raise ValueError(f"선택자 '{site.get('scrape_selector')}' 결과 없음")

        items = []
        max_items = site.get("max_items", 20)
        for card in cards[:max_items]:
            title_el = card.select_one(site.get("title_selector", "h2,h3,h1,a"))
            title = clean(title_el.get_text()) if title_el else ""
            if not title:
                continue

            link_el = card.select_one(site.get("link_selector", "a"))
            href = (link_el.get("href", "") if link_el else "") or ""
            if href and not href.startswith("http"):
                href = urljoin(url, href)

            desc_el = card.select_one(site.get("desc_selector", "p"))
            desc = clean(desc_el.get_text())[:500] if desc_el else ""

            item_id = f"scrape_{name.replace(' ', '_')}_{hash(href or title) & 0xFFFFFF:06x}"
            items.append({
                "id": item_id,
                "source_name": name,
                "source_type": "scrape",
                "title": title,
                "url": href,
                "published_at": "",
                "description": desc,
                "date_unknown": True,
            })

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
    for site in cfg.get("websites", []):
        if site.get("type") == "scrape":
            items, err = scrape_site(site)
            all_items.extend(items)
            if err:
                all_errors.append({"source": site["name"], "error": err})

    (outdir / "web_items.json").write_text(
        json.dumps({"items": all_items, "errors": all_errors}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    log.info(f"스크래핑 완료: {len(all_items)}건, {len(all_errors)}개 실패")


if __name__ == "__main__":
    main()
