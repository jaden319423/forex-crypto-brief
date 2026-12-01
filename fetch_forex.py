#!/usr/bin/env python3
"""抓取外汇新闻源 → forex_news.json（供 generate_forex.py 生成 FX 简报）。

源（沿用 forex-brief 本地版的口径）：
- Finance Magnates：forex feed（RSS）+ latest.xml（sitemap 补漏）
- FX News Group：主 feed + regulatory 分类 feed
- FinanceFeeds：feed（Cloudflare 拦普通客户端，curl_cffi Chrome 指纹直连）
- IOSCO：Media Releases RSS（I-SCAN CSV 大文件云端不抓，由 IOSCO RSS 覆盖警示公告）
- Fazzaco：WAF 拦截，仍无法直抓（probe 标注，内容靠 LLM 素材外的搜索通道，云端管线不覆盖）
"""
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from curl_cffi import requests as cr

TZ8 = timezone(timedelta(hours=8))
NOW = datetime.now(TZ8)
WINDOW_HOURS = 36

SOURCES = [
    ("FM", "https://www.financemagnates.com/forex/feed/", "rss"),
    ("FM", "https://www.financemagnates.com/latest.xml", "sitemap"),
    ("FXNG", "https://fxnewsgroup.com/feed/", "rss"),
    ("FXNG", "https://fxnewsgroup.com/category/forex-news/regulatory/feed/", "rss"),
    ("FF", "https://financefeeds.com/feed/", "rss"),
    ("IOSCO", "https://www.iosco.org/rss/rss.xml", "rss"),
]
PROBE = [("FZ", "https://cn.fazzaco.com/", "WAF 拦截服务器直连，内容经搜索通道收录")]


def parse_feed(xml_bytes: bytes, kind: str) -> list:
    out = []
    if kind == "rss":
        root = ET.fromstring(xml_bytes)
        for item in root.iter():
            if item.tag.split("}")[-1] not in ("item", "entry"):
                continue
            title = link = date_str = None
            for ch in item:
                tag = ch.tag.split("}")[-1]
                if tag == "title" and ch.text:
                    title = ch.text.strip()
                elif tag == "link":
                    link = (ch.get("href") or ch.text or "").strip() or link
                elif tag in ("pubDate", "published", "updated") and ch.text:
                    date_str = date_str or ch.text.strip()
            if title and link:
                t = None
                if date_str:
                    try:
                        t = parsedate_to_datetime(date_str)
                        if t.tzinfo is None:
                            t = t.replace(tzinfo=timezone.utc)
                    except Exception:
                        t = None
                out.append({"title": title, "url": link, "dt": t})
    else:  # sitemap
        ns = {"n": "http://www.sitemaps.org/schemas/sitemap/0.9",
              "news": "http://www.google.com/schemas/sitemap-news/0.9"}
        root = ET.fromstring(xml_bytes)
        for u in root.findall("n:url", ns):
            loc = u.findtext("n:loc", "", ns)
            pub = u.findtext("news:news/news:publication_date", "", ns)
            title = (u.findtext("news:news/news:title", "", ns) or loc).strip()
            t = None
            if pub:
                try:
                    t = datetime.fromisoformat(pub.replace("Z", "+00:00"))
                except Exception:
                    t = None
            out.append({"title": title, "url": loc, "dt": t})
    return out


def main():
    result = {"fetched_at": NOW.strftime("%Y-%m-%d %H:%M"), "tz": "UTC+8",
              "sources": [], "items": [], "failed": []}
    seen = set()
    for abbr, url, kind in SOURCES:
        status = {"source": abbr, "url": url, "ok": False, "count": 0, "error": ""}
        try:
            r, used = None, ""
            for imp in ("chrome", "chrome124", "edge101", "safari184_1"):
                try:
                    r = cr.get(url, impersonate=imp, timeout=30)
                    used = imp
                    if r.status_code == 200 and b"Just a moment" not in r.content[:2000]:
                        break
                    r = None  # challenge 页当作失败继续换指纹
                except Exception:
                    r = None
            if r is None:
                raise RuntimeError("all impersonations failed (Cloudflare challenge)")
            r.raise_for_status()
            parsed = parse_feed(r.content, kind)
            status["ok"], status["count"] = True, len(parsed)
            status["impersonate"] = used
            for it in parsed:
                if it["url"] in seen:
                    continue
                dt = it["dt"]
                if dt is None:
                    dt = NOW - timedelta(hours=WINDOW_HOURS)  # 无时间戳按窗口边缘处理
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                dt = dt.astimezone(TZ8)
                if (NOW - dt) > timedelta(hours=WINDOW_HOURS):
                    continue
                seen.add(it["url"])
                result["items"].append({
                    "source": abbr,
                    "title": re.sub(r"\s+", " ", it["title"])[:180],
                    "url": it["url"],
                    "time": dt.strftime("%m/%d %H:%M"),
                })
        except Exception as e:
            status["error"] = str(e)[:120]
            result["failed"].append({"source": abbr, "url": url, "error": str(e)[:120]})
        result["sources"].append(status)
        print(f"[FX] {abbr} {url[:48]}... -> {status['count']} parsed, ok={status['ok']}")

    for abbr, url, note in PROBE:
        ok = False
        try:
            cr.get(url, impersonate="chrome", timeout=15)
            ok = True
        except Exception:
            pass
        result["sources"].append({"source": abbr, "url": url, "ok": False, "count": 0,
                                  "probe": True, "error": note + ("（本次探测直连可用，异常）" if ok else "")})
        print(f"[FX] {abbr} probe ok={ok}")

    result["items"].sort(key=lambda x: x["time"], reverse=True)
    Path("forex_news.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"TOTAL: {len(result['items'])} items | failed: {[f['source'] for f in result['failed']]}")
    if len([s for s in result["sources"] if s.get("ok")]) < 3:
        sys.exit(2)


if __name__ == "__main__":
    main()
