#!/usr/bin/env python3
"""Round-3 official typ ingest. IDs start after existing index max."""
from __future__ import annotations
import json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path("/workspace/legal-workplace-kb/tools")))
from ingest_round2 import (
    DATA, ROOT, cut_nav, cn_to_n, existing_index, extract_issue, norm,
    section_map, slugify, split_by, squeeze_cjk, statutes_from, theme_of,
    tips_angles, to_case,
)

TXT = Path("/tmp/kb3/txt")
QA = Path("/tmp/kb3/qa.md")


def parse_sichuan(path: Path) -> list[dict]:
    t = squeeze_cjk(path.read_text())
    idxs = [m.start() for m in re.finditer(r"案例\s*1\.", t)]
    start = 0
    for i in idxs:
        if "基本案情" in t[i:i+500]:
            start = i
            break
    t = t[start:]
    parts = split_by(t, r"案例\s*(?P<num>\d+)\.\s*(?P<title>[^\n]{8,120})")
    items = []
    seen = set()
    for p in parts:
        if "基本案情" not in (p["head"] + p["body"])[:400]:
            continue
        if "……" in p["title"] or p["num"] in seen:
            continue
        seen.add(p["num"])
        title = re.sub(r"[？?]+$", "", norm(p["title"]))
        sec = section_map(p["head"] + "\n" + p["body"], [
            ("facts", r"基本案情"),
            ("req", r"(申请人请求|诉讼请求)"),
            ("result", r"处理结果"),
            ("analysis", r"案例分析"),
            ("typ", r"典型意义"),
        ])
        items.append({"n": str(int(p["num"])), "title": title, "sec": sec, "raw": p["body"]})
    return items


def parse_shanghai() -> list[dict]:
    items = []
    files = [
        (TXT / "sh1html.txt", "https://rsj.sh.gov.cn/dzb/rsj/2026-06-04/aid/02-01.html", "2026-06-04"),
        (TXT / "sh2html.txt", "https://rsj.sh.gov.cn/dzb/rsj/2026-06-11/aid/02-01.html", "2026-06-11"),
        (TXT / "sh3html.txt", "https://rsj.sh.gov.cn/dzb/rsj/2026-06-18/aid/02-01.html", "2026-06-18"),
        (TXT / "sh4html.txt", "https://rsj.sh.gov.cn/dzb/rsj/2026-06-25/aid/02-01.html", "2026-06-25"),
    ]
    for path, url, pub in files:
        t = cut_nav(path.read_text())
        parts = split_by(t, r"(?P<num>\d+)\s*典型案例\n(?P<title>[^\n]+)")
        for p in parts:
            if "基本案情" not in (p["head"] + p["body"]):
                continue
            sec = section_map(p["head"] + "\n" + p["body"], [
                ("facts", r"基本案情"),
                ("result", r"(仲裁结果|裁判结果|处理结果)"),
                ("typ", r"典型意义"),
            ])
            items.append({
                "n": str(int(p["num"])),
                "title": norm(p["title"]),
                "sec": sec,
                "raw": p["body"],
                "source_url": url,
                "pub_date": pub,
            })
    return items


def parse_hunan2023(path: Path) -> list[dict]:
    t = cut_nav(path.read_text())
    m = re.search(r"案例一", t)
    # start at first 案例一 that has 基本案情
    idxs = [x.start() for x in re.finditer(r"案例一", t)]
    start = 0
    for i in idxs:
        if "基本案情" in t[i:i+600]:
            start = i
            break
    t = t[start:]
    parts = split_by(t, r"案例(?P<num>[一二三四五六七八九十])\s*(?P<title>[^\n]+)")
    items = []
    for p in parts:
        blob = p["head"] + p["body"]
        if "基本案情" not in blob and "【基本案情】" not in blob:
            continue
        title = norm(p["title"])
        parties = ""
        if "——" in title:
            title, parties = [x.strip() for x in title.split("——", 1)]
        sec = section_map(blob, [
            ("facts", r"【?基本案情】?"),
            ("result", r"【?(裁判要旨|裁判结果|处理结果)】?"),
            ("typ", r"【?典型意义】?"),
        ])
        if parties:
            sec["parties"] = parties
        items.append({"n": cn_to_n(p["num"]), "title": title, "sec": sec, "raw": p["body"], "parties": parties})
    return items


def parse_henan_joint(path: Path) -> list[dict]:
    t = cut_nav(path.read_text())
    idxs = [m.start() for m in re.finditer(r"案例一", t)]
    start = 0
    for i in idxs:
        if "基本案情" in t[i:i+500]:
            start = i
            break
    t = t[start:]
    parts = split_by(t, r"案例(?P<num>[一二三四五六七八九十])\n(?P<title>[^\n]+)")
    items = []
    for p in parts:
        if "基本案情" not in (p["head"] + p["body"]):
            continue
        # title may continue on same line already
        title = norm(p["title"])
        sec = section_map(p["head"] + "\n" + p["body"], [
            ("facts", r"基本案情"),
            ("req", r"(申请人请求|诉讼请求)"),
            ("result", r"处理结果"),
            ("analysis", r"案例分析"),
            ("typ", r"典型意义"),
        ])
        items.append({"n": cn_to_n(p["num"]), "title": title, "sec": sec, "raw": p["body"]})
    return items


def parse_guancheng(path: Path) -> list[dict]:
    t = cut_nav(path.read_text())
    # skip TOC: start at body 案例一 先就业
    idxs = [m.start() for m in re.finditer(r"案例一", t)]
    start = 0
    for i in idxs:
        if "简要案情" in t[i:i+250] or "基本案情" in t[i:i+250]:
            start = i
            break
    t = t[start:]
    parts = split_by(t, r"案例(?P<num>[一二三四五六七八九十])\n(?P<title>[^\n]+)")
    items = []
    for p in parts:
        blob = p["head"] + p["body"]
        if "简要案情" not in blob and "基本案情" not in blob:
            continue
        sec = section_map(blob, [
            ("facts", r"【?(简要案情|基本案情)】?"),
            ("result", r"【?(裁判观点|裁判结果|裁判要旨|处理结果|法院认为)】?"),
            ("typ", r"【?(案例点评|典型意义|法官说法|案例解析)】?"),
        ])
        items.append({"n": cn_to_n(p["num"]), "title": norm(p["title"]), "sec": sec, "raw": p["body"]})
    return items


BASE_META = {
    "sc2024": {
        "parser": "sichuan",
        "path": TXT / "sc_mulu.txt",
        "pub_date": "2024-04-30",
        "court": "川渝两地人民法院或劳动人事争议仲裁机构（以官方各案表述为准）",
        "source_type": "四川省高级人民法院、重庆市高级人民法院、四川省人力资源和社会保障厅、重庆市人力资源和社会保障局联合发布的川渝劳动人事争议典型案例（官方附件全文）",
        "source_name": "川渝劳动人事争议典型案例｜四川省人力资源和社会保障厅",
        "source_url": "https://rst.sc.gov.cn/rst/zwyw/2024/4/30/1182cee10f2d4f4583cf874922df86b2.shtml",
        "slug_prefix": "sc24-",
        "outfile": "14-sc-cq-2024.json",
        "notes": "说明：全文来自四川省人社厅官网发布页所附官方Word文件《川渝劳动人事争议典型案例目录》。",
    },
    "hn2023": {
        "parser": "hunan2023",
        "path": TXT / "hn2023.txt",
        "pub_date": "2023-05-05",
        "court": "湖南省人民法院（官方发布未一律列明具体法院名称）",
        "source_type": "湖南省高级人民法院发布的劳动争议典型案例（湖南长安网转载，文章来源为湖南省高级人民法院）",
        "source_name": "湖南高院通报劳动争议案件审判工作情况并发布10个典型案例｜湖南长安网",
        "source_url": "https://www.hnzf.gov.cn/content/646749/98/12627771.html",
        "slug_prefix": "hn23-",
        "outfile": "15-hunan2023.json",
        "notes": "说明：官方发布主体为湖南省高级人民法院，本条核验页面为湖南省委政法委主办的湖南长安网转载稿，文章来源标注为湖南省高级人民法院。",
    },
    "hnzz2026": {
        "parser": "henan_joint",
        "path": TXT / "hnzz.txt",
        "pub_date": "2026-05-20",
        "court": "河南省人民法院或劳动人事争议仲裁机构（以官方各案表述为准）",
        "source_type": "河南省高级人民法院、河南省人力资源和社会保障厅联合印发的劳动人事争议典型案例（郑州市人社局官网转载）",
        "source_name": "河南省高级人民法院 河南省人力资源和社会保障厅关于印发劳动人事争议典型案例的通知｜郑州市人力资源和社会保障局",
        "source_url": "https://zzrs.zhengzhou.gov.cn/jdal/10059149.jhtml",
        "slug_prefix": "ha26-",
        "outfile": "16-henan-joint.json",
    },
    "gc2023": {
        "parser": "guancheng",
        "path": TXT / "hngc.txt",
        "pub_date": "2023-04-28",
        "court": "郑州市管城回族区人民法院",
        "source_type": "郑州市管城回族区人民法院发布的劳动争议十大典型案例（河南省高级人民法院官网刊登）",
        "source_name": "管城法院发布劳动争议十大典型案例｜河南法院网",
        "source_url": "https://www.hncourt.gov.cn/public/detail.php?id=195333",
        "slug_prefix": "gc23-",
        "outfile": "17-guancheng2023.json",
    },
}

PARSERS = {
    "sichuan": lambda p, m: parse_sichuan(p),
    "hunan2023": lambda p, m: parse_hunan2023(p),
    "henan_joint": lambda p, m: parse_henan_joint(p),
    "guancheng": lambda p, m: parse_guancheng(p),
}


def main():
    titles, nos, max_id = existing_index()
    # existing_index reads index.json which is current 204
    next_id = max_id + 1
    qa = []
    written = {}

    # Shanghai first (per-case url/pub)
    qa.append("\n## shanghai\n")
    sh_items = parse_shanghai()
    qa.append(f"parsed {len(sh_items)} raw items\n")
    sh_cases = []
    sh_meta_base = {
        "court": "上海市劳动人事争议仲裁机构或人民法院（以官方各案表述为准）",
        "source_type": "上海市人力资源和社会保障局与上海市第二中级人民法院发布的加强劳动争议纠纷裁审衔接十大典型案例",
        "source_name": "加强劳动争议纠纷裁审衔接十大典型案例｜上海市人力资源和社会保障局",
        "slug_prefix": "sh26-",
        "default_case_no": "官方发布时未公布案号",
    }
    for p in sh_items:
        meta = dict(sh_meta_base)
        meta["pub_date"] = p["pub_date"]
        meta["source_url"] = p["source_url"]
        rec = to_case(meta, p)
        if rec is None:
            qa.append(f"- #{p['n']} {p['title'][:40]} SKIP_THIN facts={len(p['sec'].get('facts') or '')}\n")
            continue
        if norm(rec["title"]) in titles:
            qa.append(f"- #{p['n']} {rec['title'][:40]} SKIP_DUP\n")
            continue
        rec["id"] = f"lwkb-{next_id:03d}"
        next_id += 1
        titles.add(norm(rec["title"]))
        sh_cases.append(rec)
        qa.append(f"- {rec['id']} #{p['n']} [{rec['theme']}] {rec['title'][:50]} facts={len(rec['facts'])} holding={len(rec['holding'])}\n")
    outp = DATA / "14-shanghai-2026.json"
    # keep numbering: I'll use 14-sc, so shanghai as 14b or 18
    outp = DATA / "18-shanghai-2026.json"
    outp.write_text(json.dumps(sh_cases, ensure_ascii=False, indent=2), encoding="utf-8")
    written[outp.name] = sh_cases
    qa.append(f"wrote {len(sh_cases)} -> {outp}\n")

    for key, meta in BASE_META.items():
        path = meta["path"]
        qa.append(f"\n## {key} {path} exists={path.exists()}\n")
        if not path.exists():
            qa.append("MISSING\n")
            continue
        try:
            parsed = PARSERS[meta["parser"]](path, meta)
        except Exception as ex:
            qa.append(f"PARSER ERROR: {ex}\n")
            print(f"PARSER ERROR {key}: {ex}")
            continue
        qa.append(f"parsed {len(parsed)} raw items\n")
        cases = []
        for p in parsed:
            rec = to_case(meta, p)
            if rec is None:
                qa.append(f"- #{p.get('n')} {p.get('title','')[:40]} SKIP_THIN facts={len(p['sec'].get('facts') or '')} res={len(p['sec'].get('result') or '')}\n")
                continue
            if norm(rec["title"]) in titles:
                qa.append(f"- #{p.get('n')} {rec['title'][:40]} SKIP_DUP\n")
                continue
            rec["id"] = f"lwkb-{next_id:03d}"
            next_id += 1
            titles.add(norm(rec["title"]))
            if rec["case_no"] and "未公布" not in rec["case_no"]:
                nos.add(rec["case_no"])
            cases.append(rec)
            qa.append(f"- {rec['id']} #{p.get('n')} [{rec['theme']}] {rec['title'][:55]} facts={len(rec['facts'])} holding={len(rec['holding'])}\n")
        outp = DATA / meta["outfile"]
        outp.write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")
        written[outp.name] = cases
        qa.append(f"wrote {len(cases)} -> {outp}\n")

    QA.write_text("".join(qa), encoding="utf-8")
    total = sum(len(v) for v in written.values())
    print(f"new cases {total}, next_id {next_id}, qa={QA}")
    for k, v in written.items():
        print(f"  {k}: {len(v)}")


if __name__ == "__main__":
    main()
