#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build tools/data/35-round9.json for lwkb-772 onward."""
from __future__ import annotations
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_35_parse import parse, EX
from build_35_meta import META, SOURCES

OUT = Path("/workspace/legal-workplace-kb/tools/data/35-round9.json")
MISSING_NO = "官方发布时未公布案号"
MISSING_DATE = "官方发布时未公布具体裁判 / 裁决日期"

def main():
    cases = []
    ids = []
    for m in META:
        src = SOURCES[m["src"]]
        facts, holding = parse((EX / m["extract"]).read_text())
        c = {
            "id": m["id"],
            "slug": m["slug"],
            "title": m["title"],
            "parties": m["parties"],
            "theme": m["theme"],
            "tags": m["tags"],
            "court": m["court"],
            "pub_date": src["pub"],
            "source_type": src["type"],
            "source_name": src["name"],
            "source_url": src["url"],
            "notes": src["note"] + ((" " + m["extra_note"]) if m.get("extra_note") else ""),
            "statutes": m["statutes"],
            "facts": facts,
            "issues": m["issues"],
            "holding": holding,
            "tips": m["tips"],
            "angles": m["angles"],
            "case_no": m.get("case_no") or MISSING_NO,
            "decision_date": m.get("decision_date") or MISSING_DATE,
        }
        cases.append(c)
        ids.append(c["id"])
    nums = [int(i.split("-")[1]) for i in ids]
    assert nums == list(range(772, 772+len(nums))), nums
    assert len(cases) == 49, len(cases)
    OUT.write_text(json.dumps(cases, ensure_ascii=False, indent=2) + "\n")
    print("wrote", OUT, "n=", len(cases), "ids", ids[0], ids[-1])

if __name__ == "__main__":
    main()
