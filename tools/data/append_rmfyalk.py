#!/usr/bin/env python3
"""Append unique rmfyalk labor cases to JSONL. Dedup by source_url then case_no."""
import json, sys, os
from pathlib import Path

OUT = Path("/workspace/legal-workplace-kb/tools/data/rmfyalk-labor.jsonl")
KEYS = [
    "title", "court", "case_no", "date", "year", "source_url", "case_type",
    "cause", "keywords", "summary", "issues", "holding", "statutes",
    "search_query", "library_no",
]

def load_existing():
    urls, nos = set(), set()
    rows = []
    if OUT.exists():
        for line in OUT.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            rows.append(obj)
            if obj.get("source_url"):
                urls.add(obj["source_url"])
            if obj.get("case_no"):
                nos.add(obj["case_no"])
    return rows, urls, nos

def normalize_url(u: str) -> str:
    if not u:
        return u
    u = u.strip()
    if u.startswith("./"):
        u = "https://rmfyalk.court.gov.cn/view/" + u[2:]
    elif u.startswith("/view/"):
        u = "https://rmfyalk.court.gov.cn" + u
    elif u.startswith("/"):
        u = "https://rmfyalk.court.gov.cn" + u
    return u

def main():
    incoming = json.loads(sys.stdin.read() or "[]")
    if isinstance(incoming, dict):
        incoming = incoming.get("cases", incoming.get("rows", [incoming]))
    rows, urls, nos = load_existing()
    added = []
    skipped = 0
    skipped_year = 0
    for obj in incoming:
        url = normalize_url(obj.get("source_url") or "")
        obj["source_url"] = url
        if not url or "rmfyalk.court.gov.cn" not in url or "content.html" not in url:
            skipped += 1
            continue
        year = obj.get("year")
        if year is not None and str(year).isdigit() and int(year) < 2021:
            skipped_year += 1
            continue
        # date-based skip if year empty but date present
        date = (obj.get("date") or "")
        if (not year) and date:
            y = date[:4]
            if y.isdigit() and int(y) < 2021:
                skipped_year += 1
                continue
        if url in urls or (obj.get("case_no") and obj["case_no"] in nos):
            skipped += 1
            continue
        # keep only known keys, empty string for missing
        out = {k: obj.get(k, "") if obj.get(k, "") is not None else "" for k in KEYS}
        # don't write rows without a real url (already checked)
        rows.append(out)
        urls.add(url)
        if out.get("case_no"):
            nos.add(out["case_no"])
        added.append({"title": out.get("title"), "case_no": out.get("case_no"), "source_url": url, "date": out.get("date")})
    # rewrite file atomically for consistency
    tmp = OUT.with_suffix(".jsonl.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    tmp.replace(OUT)
    print(json.dumps({"added": len(added), "skipped_dup": skipped, "skipped_year": skipped_year, "total": len(rows), "new": added}, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
