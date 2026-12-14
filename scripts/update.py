#!/usr/bin/env python3
"""Fetch RSS feeds from feeds.json and merge new items into data/news.json.
Standard library only. Run: python scripts/update.py"""
import hashlib, html, json, re, sys, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEEP_DAYS, MAX_ITEMS = 120, 2000
UA = {"User-Agent": "Mozilla/5.0 (india-industry-tracker; personal project)"}

def clean(s):
    s = re.sub(r"<[^>]+>", " ", html.unescape(s or ""))
    return re.sub(r"\s+", " ", s).strip()

def parse_date(s):
    try:
        d = parsedate_to_datetime(s)
        return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
    except Exception:
        return datetime.now(timezone.utc)

def guess_sector(text, kw):
    t = " " + text.lower() + " "
    best, score = "General", 0
    for sector, words in kw.items():
        n = sum(t.count(w) for w in words)
        if n > score:
            best, score = sector, n
    return best

def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return ET.fromstring(r.read())

def items(root):
    for it in root.iter("item"):
        src = clean(it.findtext("source"))
        title = clean(it.findtext("title"))
        desc = clean(it.findtext("description"))
        link = (it.findtext("link") or "").strip()
        # Google News descriptions just repeat related headlines, so use the outlet name instead
        if "news.google.com" in link or desc.lower().startswith(title.lower()[:40]):
            desc = ("Via " + src) if src else ""
        yield (title, link, desc, it.findtext("pubDate"))
    ns = "{http://www.w3.org/2005/Atom}"
    for it in root.iter(ns + "entry"):
        link = it.find(ns + "link")
        yield (clean(it.findtext(ns + "title")), link.get("href") if link is not None else "",
               clean(it.findtext(ns + "summary")), it.findtext(ns + "updated"))

def main():
    feeds = json.loads((ROOT / "feeds.json").read_text())
    kw = json.loads((ROOT / "keywords.json").read_text())
    path = ROOT / "data" / "news.json"
    old = json.loads(path.read_text()) if path.exists() else []
    seen = {e["u"] for e in old}
    cutoff = datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS)
    added = 0
    for f in feeds:
        try:
            root = fetch(f["url"])
        except Exception as ex:
            print(f"WARN {f['name']}: {ex}", file=sys.stderr)
            continue
        for title, link, desc, pub in items(root):
            if not title or not link or link in seen:
                continue
            d = parse_date(pub)
            if d < cutoff:
                continue
            sector = f["sector"] if f["sector"] != "auto" else guess_sector(title + " " + desc, kw)
            old.append({"id": "n" + hashlib.md5(link.encode()).hexdigest()[:10],
                        "c": f["category"], "s": sector, "t": title, "m": desc[:280],
                        "amt": None, "st": "News", "d": d.strftime("%Y-%m-%d"),
                        "u": link, "g": "", "src": f["name"], "auto": True})
            seen.add(link)
            added += 1
    old = [e for e in old if e["d"] >= cutoff.strftime("%Y-%m-%d")]
    old.sort(key=lambda e: e["d"], reverse=True)
    path.write_text(json.dumps(old[:MAX_ITEMS], indent=1, ensure_ascii=False))
    print(f"added {added}, total {min(len(old), MAX_ITEMS)}")

if __name__ == "__main__":
    main()
