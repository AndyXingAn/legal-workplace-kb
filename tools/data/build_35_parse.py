# -*- coding: utf-8 -*-
import re
from pathlib import Path

EX = Path("/workspace/legal-workplace-kb/tools/data/raw-round9/extracts")

FACT_NAMES = ("基本案情", "基本情况")
HOLD_NAMES = ("裁判结果", "处理结果", "裁决结果", "仲裁结果", "协同协作履职情况")
SIG_NAMES = ("典型意义",)

def _iter_headers(text: str):
    names = FACT_NAMES + HOLD_NAMES + SIG_NAMES
    pat = r"【(%s)】|(?:(?<=\n)|^|[。；])[ \t]*(%s)[ \t]*(?=\n|$)" % ("|".join(names), "|".join(names))
    for m in re.finditer(pat, text):
        name = m.group(1) or m.group(2)
        yield m.start(), m.end(), name

def parse(text: str) -> tuple[str, str]:
    t = text.replace("\r\n", "\n")
    headers = list(_iter_headers(t))
    fact_i = next((i for i,h in enumerate(headers) if h[2] in FACT_NAMES), None)
    hold_i = next((i for i,h in enumerate(headers) if h[2] in HOLD_NAMES and i>fact_i), None) if fact_i is not None else None
    sig_i = next((i for i,h in enumerate(headers) if h[2] in SIG_NAMES and hold_i is not None and i>hold_i), None)
    if fact_i is None or hold_i is None:
        raise ValueError(f"no facts/holding headers: {[h[2] for h in headers]}")
    fact_end = headers[hold_i][0]
    facts = re.sub(r"\s+", " ", t[headers[fact_i][1]:fact_end]).strip()
    hold_end = headers[sig_i][0] if sig_i is not None else len(t)
    holding = re.sub(r"\s+", " ", t[headers[hold_i][1]:hold_end]).strip()
    if headers[hold_i][2] == "协同协作履职情况":
        holding = "协同履职情况：" + holding
    if not facts or not holding:
        raise ValueError("empty facts or holding")
    return facts, holding

if __name__ == "__main__":
    for p in sorted(EX.glob("*.txt")):
        if p.name == "suzhou-2024-clean.txt":
            continue
        try:
            f, h = parse(p.read_text())
            print(f"OK {p.name:22} f={len(f):4} h={len(h):4} facts0={f[:18]!r}")
        except Exception as e:
            print(f"FAIL {p.name}: {e}")
