"""
analyzed/items.json → report.html 렌더링 + 브라우저 자동 오픈.
소스는 sources.yaml의 priority 순(high→medium→low)으로 정렬한다.
"""
import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import yaml

PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}

HTML = """\
<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>기술 동향 리포트 — {report_date}</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:'Segoe UI',system-ui,sans-serif;background:#f1f5f9;color:#1e293b;line-height:1.6}}
.wrap{{max-width:860px;margin:0 auto;padding:28px 20px}}
header{{margin-bottom:28px}}
h1{{font-size:1.55rem;font-weight:700;color:#0f172a}}
.sub{{color:#64748b;font-size:.9rem;margin-top:4px}}
.kpi-row{{display:flex;gap:10px;flex-wrap:wrap;margin:18px 0}}
.kpi{{background:#fff;border-radius:10px;padding:14px 20px;box-shadow:0 1px 3px rgba(0,0,0,.08);min-width:120px}}
.kpi-val{{font-size:1.9rem;font-weight:700;color:#2563eb}}
.kpi-lbl{{font-size:.78rem;color:#94a3b8;margin-top:2px}}
.source-block{{background:#fff;border-radius:10px;margin-bottom:14px;box-shadow:0 1px 3px rgba(0,0,0,.07);overflow:hidden}}
.source-hdr{{display:flex;align-items:center;gap:10px;padding:13px 18px;border-bottom:1px solid #f1f5f9}}
.source-name{{font-weight:700;font-size:1rem;color:#0f172a}}
.badge{{font-size:.72rem;padding:2px 8px;border-radius:9999px;font-weight:600}}
.badge-high{{background:#dbeafe;color:#1d4ed8}}
.badge-medium{{background:#fef3c7;color:#92400e}}
.badge-low{{background:#f1f5f9;color:#64748b}}
.cnt{{font-size:.82rem;color:#94a3b8;margin-left:auto}}
.item{{padding:13px 18px;border-bottom:1px solid #f8fafc}}
.item:last-child{{border-bottom:none}}
.item-title a{{font-weight:600;color:#1d4ed8;text-decoration:none;font-size:.97rem}}
.item-title a:hover{{text-decoration:underline}}
.item-summary{{color:#475569;font-size:.88rem;margin-top:5px}}
.item-meta{{font-size:.77rem;color:#94a3b8;margin-top:3px}}
footer{{text-align:center;font-size:.78rem;color:#94a3b8;margin-top:32px;padding-top:16px;border-top:1px solid #e2e8f0}}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>기술 동향 리포트</h1>
    <div class="sub">{report_date} · 수집 기간: {lookback_from} 이후</div>
    <div class="kpi-row">
      <div class="kpi"><div class="kpi-val">{total_sources}</div><div class="kpi-lbl">소스</div></div>
      <div class="kpi"><div class="kpi-val">{total_items}</div><div class="kpi-lbl">새 아이템</div></div>
    </div>
  </header>

  {source_blocks}

  <footer>생성: {generated_at} · 기술 동향 리서치 에이전트</footer>
</div>
</body>
</html>"""

ITEM_TMPL = """\
<div class="item">
  <div class="item-title"><a href="{url}" target="_blank" rel="noopener">{title}</a></div>
  {summary_html}
  <div class="item-meta">{meta}</div>
</div>"""

SOURCE_TMPL = """\
<div class="source-block">
  <div class="source-hdr">
    <span class="source-name">{name}</span>
    <span class="badge badge-{priority}">{priority_label}</span>
    <span class="cnt">{count}건</span>
  </div>
  {items_html}
</div>"""


def fmt_dt(iso: str) -> str:
    if not iso:
        return "날짜 미상"
    try:
        dt = datetime.fromisoformat(iso)
        return dt.strftime("%Y-%m-%d %H:%M UTC")
    except Exception:
        return iso[:10]


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--infile", required=True, help="analyzed/items.json")
    ap.add_argument("--outfile", required=True, help="report.html 출력 경로")
    ap.add_argument("--config", default="config/sources.yaml")
    ap.add_argument("--lookback-from", default="")
    args = ap.parse_args()

    # 데이터 로드
    data = json.loads(Path(args.infile).read_text(encoding="utf-8"))
    items: list[dict] = data.get("items", [])
    if not items:
        print("ERROR: 분석된 아이템이 없습니다.")
        sys.exit(1)

    # 소스별 priority 조회
    source_priority: dict[str, str] = {}
    try:
        cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
        for ch in cfg.get("youtube_channels", []):
            source_priority[ch["name"]] = ch.get("priority", "medium")
        for site in cfg.get("websites", []):
            source_priority[site["name"]] = site.get("priority", "medium")
    except Exception:
        pass

    # 소스별 그룹화
    grouped: dict[str, list[dict]] = defaultdict(list)
    for item in items:
        if item.get("analysis_status") != "failed":
            grouped[item["source_name"]].append(item)

    # priority 순 정렬
    sorted_sources = sorted(
        grouped.keys(),
        key=lambda s: PRIORITY_ORDER.get(source_priority.get(s, "medium"), 1)
    )

    # HTML 렌더링
    source_blocks = []
    for sname in sorted_sources:
        sitems = grouped[sname]
        priority = source_priority.get(sname, "medium")
        priority_label = {"high": "주요", "medium": "일반", "low": "참고"}.get(priority, priority)

        items_html = []
        for item in sitems:
            summary = item.get("summary", "")
            summary_html = f'<div class="item-summary">{esc(summary)}</div>' if summary else ""
            meta = fmt_dt(item.get("published_at", ""))
            items_html.append(ITEM_TMPL.format(
                url=esc(item.get("url", "#")),
                title=esc(item.get("title", "(제목 없음)")),
                summary_html=summary_html,
                meta=meta,
            ))

        source_blocks.append(SOURCE_TMPL.format(
            name=esc(sname),
            priority=priority,
            priority_label=priority_label,
            count=len(sitems),
            items_html="\n".join(items_html),
        ))

    now = datetime.now(timezone.utc)
    report_date = now.strftime("%Y년 %m월 %d일")
    generated_at = now.strftime("%Y-%m-%d %H:%M UTC")
    lookback_from = fmt_dt(args.lookback_from) if args.lookback_from else "이전 실행 이후"

    html = HTML.format(
        report_date=report_date,
        lookback_from=lookback_from,
        total_sources=len(sorted_sources),
        total_items=len(items),
        source_blocks="\n".join(source_blocks),
        generated_at=generated_at,
    )

    out = Path(args.outfile)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"리포트 생성: {out}")

    # 브라우저 자동 오픈
    try:
        os.startfile(str(out.resolve()))
        print("브라우저 오픈 완료")
    except Exception as e:
        print(f"브라우저 오픈 실패 (수동으로 열어주세요): {e}")


if __name__ == "__main__":
    main()
