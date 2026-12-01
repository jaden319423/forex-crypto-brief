#!/usr/bin/env python3
"""抓取 10 个币圈新闻源，输出 news_items.json 供 LLM 生成简报。

- RSS 源（4 个）：CoinDesk / The Block / Cointelegraph / Decrypt
- 网页源（6 个，Cloudflare 防护，用 curl_cffi Chrome 指纹直连）：
  DL News / PANews / 律动BlockBeats / Odaily / Foresight News / 深潮TechFlow
网页源采用通用启发式解析（新闻路径特征 + 标题长度过滤），
把"筛选真新闻"的工作交给下游 LLM，脚本只负责把候选捞全。
"""
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from curl_cffi import requests as cr

TZ8 = timezone(timedelta(hours=8))
NOW = datetime.now(TZ8)
WINDOW_HOURS = 36  # RSS 时间过滤窗口

RSS_SOURCES = {
    "CD": "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "TB": "https://www.theblock.co/rss.xml",
    "CT": "https://cointelegraph.com/rss",
    "DT": "https://decrypt.co/feed",
}

WEB_SOURCES = [
    ("CD", "https://www.coindesk.com/latest-crypto-news"),
    ("DL", "https://www.dlnews.com/articles/"),
    ("PA", "https://www.panewslab.com/zh/"),
    ("BB", "https://www.theblockbeats.info/newsflash"),
    ("OD", "https://www.odaily.news/"),
    ("FN", "https://foresightnews.pro/"),
    ("TF", "https://www.techflowpost.com/"),
]

# 常见新闻路径特征（用于网页源候选过滤）
NEWS_PATH_RE = re.compile(
    r"/(news|articles?|flash|newsflash|post|newsletter|detail|latest-crypto-news|zh-CN"
    r"|markets?|policy|business|tech|defi|deals|learn|learn/|opinion|research|web3|ecosystems)"
    r"/", re.I)
JUNK_RE = re.compile(r"(登录|注册|下载|关于我们|联系|privacy|terms|cookie|sign-?in|sign-?up"
                     r"|subscribe|newsletter-signup|/tag/|/topic/|/column/|/author|/videos?|"
                     r"/category/|javascript:|#)", re.I)


def fetch_rss(code: str, url: str) -> list:
    """解析 RSS/Atom，返回窗口内的条目。"""
    r = cr.get(url, impersonate="chrome", timeout=20)
    r.raise_for_status()
    root = ET.fromstring(r.content)
    items = []
    for item in root.iter():
        tag = item.tag.split("}")[-1]
        if tag != "item" and tag != "entry":
            continue
        title = link = date_str = None
        for child in item:
            ctag = child.tag.split("}")[-1]
            if ctag == "title" and child.text:
                title = child.text.strip()
            elif ctag == "link":
                link = (child.get("href") or child.text or "").strip() or link
            elif ctag in ("pubDate", "published", "updated", "date") and child.text:
                date_str = date_str or child.text.strip()
        if not title or not link:
            continue
        t = None
        if date_str:
            try:
                t = parsedate_to_datetime(date_str)
                if t.tzinfo is None:
                    t = t.replace(tzinfo=timezone.utc)
                t = t.astimezone(TZ8)
            except Exception:
                t = None
        if t and (NOW - t) > timedelta(hours=WINDOW_HOURS):
            continue
        items.append({
            "source": code,
            "title": title,
            "url": link,
            "time": t.strftime("%m/%d %H:%M") if t else "",
        })
    # 同一 item 的 link 可能被 entry 里的多重 link 覆盖，去重
    seen, out = set(), []
    for it in items:
        if it["url"] not in seen:
            seen.add(it["url"])
            out.append(it)
    return out


def fetch_web(code: str, url: str) -> list:
    """网页源：curl_cffi 直连 + BeautifulSoup 收集新闻候选链接。"""
    from bs4 import BeautifulSoup
    r = cr.get(url, impersonate="chrome", timeout=25)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    items, seen = [], set()
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith("/"):
            m = re.match(r"(https?://[^/]+)", url)
            href = m.group(1) + href
        if not href.startswith("http"):
            continue
        text = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
        if len(text) < 12 or len(text) > 200:
            continue
        if JUNK_RE.search(href) or JUNK_RE.search(text):
            continue
        # 快讯类站点标题常含时间前缀（如 "09:15  "），去掉
        text = re.sub(r"^\d{1,2}:\d{2}\s*", "", text)
        if not NEWS_PATH_RE.search(href):
            continue
        if href in seen or text in seen:
            continue
        seen.add(href)
        seen.add(text)
        items.append({"source": code, "title": text[:160], "url": href, "time": ""})
        if len(items) >= 28:
            break
    return items


def main():
    out = {"fetched_at": NOW.strftime("%Y-%m-%d %H:%M"), "tz": "UTC+8",
           "sources": {}, "failed": []}
    for code, url in RSS_SOURCES.items():
        try:
            out["sources"][code] = fetch_rss(code, url)
            print(f"[RSS] {code}: {len(out['sources'][code])} items")
        except Exception as e:
            out["failed"].append({"source": code, "via": "rss", "error": str(e)[:120]})
            print(f"[RSS] {code}: FAILED {str(e)[:80]}")
    for code, url in WEB_SOURCES:
        try:
            items = fetch_web(code, url)
            prev = out["sources"].get(code, [])
            # RSS 已拿到该源时合并去重
            seen = {i["url"] for i in prev}
            merged = prev + [i for i in items if i["url"] not in seen]
            out["sources"][code] = merged
            print(f"[WEB] {code}: +{len(items)} items (total {len(merged)})")
        except Exception as e:
            if code not in out["sources"]:
                out["failed"].append({"source": code, "via": "web", "error": str(e)[:120]})
            print(f"[WEB] {code}: FAILED {str(e)[:80]}")

    with open("news_items.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    total = sum(len(v) for v in out["sources"].values())
    print(f"TOTAL: {total} items | failed: {[x['source'] for x in out['failed']]}")
    # 抓取源少于 7 个视为严重失败，退出码非 0 让 Actions 标红
    if len(out["sources"]) < 7:
        sys.exit(2)


if __name__ == "__main__":
    main()
