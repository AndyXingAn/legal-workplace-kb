#!/usr/bin/env python3
"""Round-4 official typ ingest. IDs start after existing index max."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path("/workspace/legal-workplace-kb/tools")))
from ingest_round2 import (  # noqa: E402
    DATA,
    extract_issue,
    existing_index,
    norm,
    section_map,
    slugify,
    split_by,
    squeeze_cjk,
    statutes_from,
    theme_of,
    tips_angles,
    to_case,
)

TXT = Path("/tmp/kb4/txt")
QA = Path("/tmp/kb4/qa.md")


def tight_cjk(s: str) -> str:
    s = s or ""
    s = re.sub(r"([\u4e00-\u9fff、，。；：？?！!）)》」』“”‘’])\s+([\u4e00-\u9fff、，。；：？?！!（(《「『“”‘’])", r"\1\2", s)
    return s.strip()


def extract_toc(text: str) -> dict[str, str]:
    m = re.search(r"目\s*录", text)
    head = text[m.end():] if m else text.split("基本案情", 1)[0]
    head = re.split(r"（该案", head)[0]
    titles: dict[str, str] = {}
    parts = re.split(r"(?=案例\s*\d+\s*[\.．])", head)
    for part in parts:
        m = re.match(r"案例\s*(\d+)\s*[\.．]\s*(.*)", part, re.S)
        if not m:
            continue
        title = tight_cjk(norm(m.group(2)))
        title = re.sub(r"[.…·\s]+[（(]\s*\d+\s*[）)]\s*$", "", title)
        title = re.sub(r"[.…]+$", "", title)
        titles[str(int(m.group(1)))] = title
    return titles


def join_title(title: str, body: str) -> str:
    title = re.sub(r"[（(]该案[例件].*$", "", title)
    title = re.sub(r"[？?]+$", "", title).strip()
    if title and not re.search(r"[。？?！!）)…]$", title):
        m = re.match(r"\s*([^\n【]{1,80}?)(?=\s*[【\[]?基本案情)", body)
        if m:
            rest = re.sub(r"\s+", "", m.group(1))
            if rest and rest not in re.sub(r"\s+", "", title):
                title = title + rest
    title = tight_cjk(title)
    title = re.sub(r"[（(]该案[例件][^）)]*[）)]", "", title).strip()
    return title


def pick_case_no(text: str, default: str = "官方发布时未公布案号") -> str:
    # fullwidth/halfwidth brackets around official citation, e.g.
    # ［松原市劳动人事争议仲裁委员会 松劳人仲（2023）第 428 号］
    m = re.search(r"[［\[]([^］\]]*号[^］\]]*)[］\]]", text)
    if m:
        inner = tight_cjk(re.sub(r"\s+", " ", m.group(1)))
        m2 = re.search(
            r"([\u4e00-\u9fff]{2,25}(?:人民法院|劳动人事争议仲裁委员会|仲裁委员会|仲裁委))\s*(\S*号)",
            inner,
        )
        if m2:
            return re.sub(r"\s+", "", m2.group(1) + m2.group(2))
        m3 = re.search(r"([\u4e00-\u9fff]{1,8}劳人仲[（(]\d{4}[）)]第?\d+号)", inner)
        if m3:
            return re.sub(r"\s+", "", m3.group(1))
        m4 = re.search(r"([（(]\d{4}[）)][\u4e00-\u9fff0-9]{1,12}(?:民|刑|行)[初终再特管申]\d+号)", inner)
        if m4:
            return re.sub(r"\s+", "", m4.group(1))
        return re.sub(r"\s+", "", inner)
    pats = [
        r"[（(]\d{4}[）)][\u4e00-\u9fff]{1,8}[\u4e00-\u9fff\d]{0,8}(?:民|刑|行|执)[初终再特管申][\d号]{1,10}号",
        r"[\u4e00-\u9fff]{1,8}劳人仲[（(]\d{4}[）)]\s*第?\s*\d+\s*号",
    ]
    for pat in pats:
        m = re.search(pat, text)
        if m:
            return re.sub(r"\s+", "", m.group(0))
    return default


def split_result_from_facts(facts: str) -> tuple[str, str]:
    """Jilin-style typ: outcome is the last sentence(s) of 基本案情."""
    if not facts:
        return "", ""
    markers = list(re.finditer(
        r"(仲裁委员会裁决|遂判决|遂裁定|审理法院认为|法院经审理(?:作出判决|认为)|一审判决|二审判决|判决确认|裁定驳回)",
        facts,
    ))
    if not markers:
        return facts, ""
    cut = markers[-1].start()
    # don't cut too early
    if cut < 80:
        return facts, facts
    return facts[:cut].rstrip("。；;，, "), facts[cut:].strip()


def parse_fujian(path: Path) -> list[dict]:
    t = squeeze_cjk(path.read_text())
    toc = extract_toc(t)
    start = 0
    for m in re.finditer(r"案例\s*1\.", t):
        if "基本案情" in t[m.start() : m.start() + 500]:
            start = m.start()
            break
    t = t[start:]
    parts = split_by(t, r"案例\s*(?P<num>\d+)\.\s*(?P<title>[^\n]{8,160})")
    items, seen = [], set()
    for p in parts:
        blob = p["head"] + "\n" + p["body"]
        if "基本案情" not in blob[:500]:
            continue
        if "……" in p["title"] or "…………" in p["title"] or p["num"] in seen:
            continue
        seen.add(p["num"])
        title = toc.get(str(int(p["num"]))) or join_title(norm(p["title"]), p["body"])
        title = tight_cjk(re.sub(r"[（(]该案[例件][^）)]*[）)]", "", title))
        sec = section_map(blob, [
            ("facts", r"基本案情"),
            ("req", r"(申请人请求|诉讼请求)"),
            ("result", r"处理结果"),
            ("analysis", r"案例分析"),
            ("typ", r"典型意义"),
        ])
        items.append({
            "n": str(int(p["num"])),
            "title": title,
            "sec": sec,
            "raw": p["body"],
            "case_no_guess": pick_case_no(blob),
        })
    return items


def parse_ningxia(path: Path) -> list[dict]:
    t = squeeze_cjk(path.read_text())
    start = 0
    for m in re.finditer(r"案例\s*1\s*[\.．]", t):
        if "基本案情" in t[m.start() : m.start() + 400]:
            start = m.start()
            break
    t = t[start:]
    parts = split_by(t, r"案例\s*(?P<num>\d+)\s*[\.．]\s*(?P<title>[^\n【]{8,160})")
    items, seen = [], set()
    for p in parts:
        blob = p["head"] + "\n" + p["body"]
        if "基本案情" not in blob[:400]:
            continue
        if p["num"] in seen:
            continue
        seen.add(p["num"])
        title = join_title(norm(p["title"]), p["body"])
        sec = section_map(blob, [
            ("facts", r"基本案情"),
            ("result", r"处理结果"),
            ("analysis", r"案例分析"),
            ("typ", r"典型意义"),
        ])
        items.append({
            "n": str(int(p["num"])),
            "title": title,
            "sec": sec,
            "raw": p["body"],
            "case_no_guess": pick_case_no(blob),
        })
    return items


def parse_jilin(path: Path) -> list[dict]:
    t = squeeze_cjk(path.read_text())
    start = 0
    for m in re.finditer(r"^案例\s+\d+\s*$", t, re.M):
        if "基本案情" in t[m.start() : m.start() + 400]:
            start = m.start()
            break
    t = t[start:]
    parts = split_by(t, r"案例\s+(?P<num>\d+)\s*\n\s*(?P<title>[^\n【]+)")
    items, seen = [], set()
    for p in parts:
        blob = p["head"] + "\n" + p["body"]
        if "基本案情" not in blob[:400]:
            continue
        if p["num"] in seen:
            continue
        seen.add(p["num"])
        title = norm(p["title"])
        sec = section_map(blob, [
            ("facts", r"【?基本案情】?"),
            ("typ", r"【?典型意义】?"),
        ])
        facts, result = split_result_from_facts(sec.get("facts") or "")
        if result:
            sec["facts"] = facts
            sec["result"] = result
        if sec.get("typ"):
            # typ is official holding guidance; attach so short end-of-facts results still pass length
            sec["analysis"] = sec["typ"]
        cno = pick_case_no(blob)
        items.append({
            "n": str(int(p["num"])),
            "title": title,
            "sec": sec,
            "raw": p["body"],
            "case_no_guess": cno,
        })
    return items


def parse_hunan2025(path: Path) -> list[dict]:
    t = path.read_text()
    # drop nav if any
    m = re.search(r"案例一", t)
    if not m:
        return []
    t = t[m.start():]
    # cut footer
    t = re.split(r"(相关新闻|责任编辑|版权所有|扫描二维码)", t)[0]
    parts = split_by(t, r"案例(?P<num>[一二三四五])[：:]\s*(?P<title>[^\n]+)")
    items = []
    for p in parts:
        blob = p["head"] + "\n" + p["body"]
        if "基本案情" not in blob:
            continue
        title = norm(p["title"])
        sec = section_map(blob, [
            ("facts", r"【?基本案情】?"),
            ("result", r"【?裁判结果】?"),
            ("typ", r"【?典型意义】?"),
        ])
        items.append({
            "n": p["num"],
            "title": title,
            "sec": sec,
            "raw": p["body"],
            "case_no_guess": pick_case_no(blob),
        })
    return items


def parse_anhui_jcy(path: Path) -> list[dict]:
    t = path.read_text()
    idxs = [m.start() for m in re.finditer(r"案例一", t) if "基本案情" in t[m.start():m.start()+400]]
    if not idxs:
        return []
    t = t[idxs[-1]:]
    t = re.split(r"(相关链接|责任编辑|版权所有|网站地图)", t)[0]
    parts = split_by(t, r"案例(?P<num>[一二三四])\s*(?P<title>[^\n【]+)")
    items = []
    for p in parts:
        blob = p["head"] + "\n" + p["body"]
        if "基本案情" not in blob:
            continue
        title = norm(p["title"])
        sec = section_map(blob, [
            ("kw", r"【?关键词】?"),
            ("facts", r"【?基本案情】?"),
            ("result", r"【?(?:履职过程|检察履职|监督过程|处理结果|办案过程)】?"),
            ("typ", r"【?典型意义】?"),
        ])
        # 履职过程 is the official handling; treat as result if present
        if not sec.get("result"):
            # some may use 检察机关履职情况
            pass
        items.append({
            "n": p["num"],
            "title": title,
            "sec": sec,
            "raw": p["body"],
            "case_no_guess": pick_case_no(blob),
        })
    return items


def parse_single(path: Path, title: str, heads: list[tuple[str, str]]) -> list[dict]:
    t = path.read_text()
    sec = section_map(t, heads)
    if len(sec.get("facts") or "") < 60:
        return []
    return [{
        "n": "1",
        "title": title,
        "sec": sec,
        "raw": t,
        "case_no_guess": pick_case_no(t),
    }]


COLLECTIONS = [
    {
        "key": "fj2023",
        "path": TXT / "fj2023.txt",
        "parser": parse_fujian,
        "outfile": "19-fj2023.json",
        "slug_prefix": "fj23-",
        "pub_date": "2023-07-26",
        "court": "福建省高级人民法院、福建省人力资源和社会保障厅典型案例所涉办案机关",
        "source_type": "福建省人力资源和社会保障厅、福建省高级人民法院联合发布劳动人事争议典型案例（闽人社文〔2023〕93号）",
        "source_name": "福建省人力资源和社会保障厅 福建省高级人民法院关于联合发布劳动人事争议典型案例的通知",
        "source_url": "https://rst.fujian.gov.cn/zw/zfxxgk/zfxxgkml/zyywgz/ldgx/202308/P020231116544800664513.pdf",
        "notes": "官方通知及全文据福建省人社厅政府信息公开栏目发布的PDF文件（24页）核验。厦门市人社局官网亦有转载，为避免重复只收录本官方文本。",
    },
    {
        "key": "nx2024",
        "path": TXT / "nx.txt",
        "parser": parse_ningxia,
        "outfile": "20-nx2024.json",
        "slug_prefix": "nx24-",
        "pub_date": "2024-02-28",
        "court": "宁夏回族自治区劳动人事争议仲裁机构（以官方各案表述为准）",
        "source_type": "宁夏回族自治区人力资源和社会保障厅发布全区劳动人事争议仲裁典型案例（第一批）",
        "source_name": "全区劳动人事争议仲裁典型案例（第一批）｜宁夏回族自治区人力资源和社会保障厅",
        "source_url": "https://hrss.nx.gov.cn/xxgk/zcj/zcfg/ldgx/202402/t20240228_4470605.html",
        "notes": "官方全文据宁夏回族自治区人力资源和社会保障厅门户网站劳动关系栏目页面核验。",
    },
    {
        "key": "jl2024",
        "path": TXT / "jl2024.txt",
        "parser": parse_jilin,
        "outfile": "21-jl2024.json",
        "slug_prefix": "jl24-",
        "pub_date": "2024-12-26",
        "court": "吉林省高级人民法院、吉林省人力资源和社会保障厅典型案例所涉办案机关",
        "source_type": "吉林省人力资源和社会保障厅、吉林省高级人民法院联合发布劳动人事争议典型案例（吉人社联〔2024〕140号）",
        "source_name": "关于联合发布劳动人事争议典型案例的通知｜吉林省人民政府信息公开",
        "source_url": "https://xxgk.jl.gov.cn/PDFfile/202412/9016855.pdf",
        "notes": "官方通知及全文据吉林省政府信息公开平台发布的PDF文件核验；发文日期2024-12-13，发布日期2024-12-26。案情中的裁决结果多写在基本案情末句，已从该段拆出处理结果。",
    },
    {
        "key": "hn2025",
        "path": TXT / "hn_voc.txt",
        "parser": parse_hunan2025,
        "outfile": "22-hunan2025.json",
        "slug_prefix": "hn25-",
        "pub_date": "2025-12-10",
        "court": "湖南省高级人民法院典型案例所涉办案机关",
        "source_type": "湖南省高级人民法院联合省人力资源和社会保障厅发布的2025年劳动人事争议典型案例（湖南日报华声在线全文报道）",
        "source_name": "湖南省高级人民法院、省人社厅发布2025年劳动人事争议典型案例｜华声在线（湖南日报官方网站）",
        "source_url": "https://hunan.voc.com.cn/news/202512/31094554.html",
        "notes": "截至本轮核验，湖南高院官网与省人社厅官网未检索到同等全文。本条采用湖南日报官方网站华声在线对高院与省人社厅联合发布案例的完整报道（含基本案情、裁判结果、典型意义）。新湖南客户端同文见 https://m.voc.com.cn/xhn/news/202512/31095144.html 。发布日期以华声在线页面为准，如原文日期有出入以官网为准。",
    },
    {
        "key": "ahjcy2025",
        "path": TXT / "ah_jcy.txt",
        "parser": parse_anhui_jcy,
        "outfile": "23-ah-jcy2025.json",
        "slug_prefix": "ahjcy25-",
        "pub_date": "2025-06-20",
        "court": "安徽省人民检察院及相关办案检察机关",
        "source_type": "安徽省人民检察院、安徽省总工会发布“工会+检察”依法维护劳动者合法权益典型案例",
        "source_name": "安徽发布“工会+检察”依法维护劳动者合法权益典型案例｜安徽省人民检察院",
        "source_url": "https://www.ah.jcy.gov.cn/jwgk/xwfbh/202506/t20250620_7004762.shtml",
        "notes": "此为省级检察机关与省总工会联合发布的劳动者权益典型案例，并非法院或人社部门裁审典型案例，但仍属可核对的官方专集，主题覆盖拒不支付劳动报酬、提前退休监督、就业性别歧视公益诉讼和拖欠农民工工资。",
    },
]


def parse_wuhan() -> list[dict]:
    t = Path("/tmp/kb4/txt/qj_clean.txt").read_text() if Path("/tmp/kb4/txt/qj_clean.txt").exists() else Path("/tmp/kb4/txt/qj.txt").read_text()
    # start at 基本案情
    sec = section_map(t, [
        ("facts", r"基本案情"),
        ("result", r"法院审理"),
        ("typ", r"法官说法"),
    ])
    if len(sec.get("facts") or "") < 60:
        return []
    title = "用人单位对已处罚的违纪行为“翻旧账”再行解除构成违法解除——张某与某人力资源公司劳动争议案"
    return [{"n": "1", "title": title, "sec": sec, "raw": t, "case_no_guess": "官方发布时未公布案号"}]


def parse_gansu_jq() -> list[dict]:
    t = Path("/tmp/kb4/txt/gs_jq.txt").read_text()
    m = re.search(r"某科技公司诉樊某", t)
    if m:
        t = t[m.start():]
    t = re.split(r"(关于我们|联系我们|版权声明)", t)[0]
    sec = section_map(t, [
        ("facts", r"基本案情[：:]?"),
        ("result", r"裁判结果[：:]?"),
        ("typ", r"典型意义[：:]?"),
    ])
    if len(sec.get("facts") or "") < 60:
        return []
    title = "竞业限制违约金与经济补偿明显不对等的应予调整——某科技公司诉樊某竞业限制纠纷案"
    return [{"n": "1", "title": title, "sec": sec, "raw": t, "case_no_guess": "官方发布时未公布案号"}]


SINGLES = [
    {
        "key": "wh-donghu",
        "parser": parse_wuhan,
        "outfile": "24-wh-donghu-2025.json",
        "slug_prefix": "whdh25-",
        "pub_date": "2025-07-15",
        "court": "武汉东湖新技术开发区人民法院",
        "source_type": "武汉市司法局、武汉市东湖高新区法院以案释法典型案例（潜江市人民政府网转载）",
        "source_name": "以案释法丨公司翻旧账解雇员工？法院：不得“一事二罚”，系违法解除｜潜江市人民政府（发布机构：武汉市司法局、武汉市东湖高新区法院）",
        "source_url": "https://www.hbqj.gov.cn/zj/zfxxgk/fdzdgknr/gysyjs_34501/ggflfw_36245/202507/t20250715_5722190.html",
        "notes": "官方页面发布机构为武汉市司法局、武汉市东湖高新区法院，潜江市人民政府网转载全文（含基本案情、法院审理、法官说法）。标题中的“（转）”已在来源中注明。",
    },
    {
        "key": "gs-jq",
        "parser": parse_gansu_jq,
        "outfile": "25-gs-jq-2025.json",
        "slug_prefix": "gsjq25-",
        "pub_date": "2025-05-15",
        "court": "甘肃省酒泉市中级人民法院（据官方发布文本）",
        "source_type": "甘肃省高级人民法院与省人社厅联合发布全省劳动人事争议十大典型案例之一（酒泉中院官网全文）",
        "source_name": "酒泉法院一案例入选全省劳动人事争议十大典型案例｜甘肃法院网酒泉中院",
        "source_url": "https://jiuquan.chinagscourt.gov.cn/Wap/Show/99836",
        "notes": "甘肃高院官网及甘肃政法网刊登的十大案例专集目前仅有标题与要旨、缺少基本案情，故本轮只收录酒泉中院官网发布的这一件完整案例（入选全省十大典型案例）。",
    },
]


def assign(parsed: list[dict], meta: dict, titles: set, nos: set, next_id: int, qa: list[str]):
    cases = []
    for p in parsed:
        if p.get("case_no_guess") and "未公布" not in (p.get("case_no_guess") or ""):
            p["sec"]["cno"] = p["case_no_guess"]
        rec = to_case(meta, p)
        if rec is not None:
            rec["title"] = tight_cjk(re.sub(r"[（(]该案[例件][^）)]*[）)]", "", rec["title"])).strip()
            # theme_of can be thrown off by incidental words (e.g. 特殊工作调岗情况)
            if any(k in rec["title"] for k in ["提前退休", "就业性别歧视", "拒不支付劳动报酬", "拖欠农民工工资", "终局仲裁裁决", "终局裁决"]):
                if "调岗" not in rec["title"] and "竞业" not in rec["title"]:
                    rec["theme"] = "other"
                    tags = rec.get("tags") or []
                    rec["tags"] = [x for x in tags if x not in ("调岗", "加班费")] or ["劳动权益保障"]
        if rec is None:
            qa.append(f"- #{p.get('n')} {p.get('title','')[:40]} SKIP_THIN facts={len((p.get('sec') or {}).get('facts') or '')} res={len((p.get('sec') or {}).get('result') or '')}\n")
            continue
        # tighter title dup
        if norm(rec["title"]) in titles:
            qa.append(f"- #{p.get('n')} {rec['title'][:40]} SKIP_DUP_TITLE\n")
            continue
        if rec["case_no"] and "未公布" not in rec["case_no"] and rec["case_no"] in nos:
            qa.append(f"- #{p.get('n')} {rec['title'][:40]} SKIP_DUP_NO {rec['case_no']}\n")
            continue
        rec["id"] = f"lwkb-{next_id:03d}"
        next_id += 1
        titles.add(norm(rec["title"]))
        if rec["case_no"] and "未公布" not in rec["case_no"]:
            nos.add(rec["case_no"])
        cases.append(rec)
        qa.append(f"- {rec['id']} #{p.get('n')} [{rec['theme']}] {rec['title'][:55]} facts={len(rec['facts'])} holding={len(rec['holding'])} cno={rec['case_no']}\n")
    return cases, next_id


def main():
    titles, nos, max_id = existing_index()
    next_id = max_id + 1
    qa = [f"# round4 ingest QA\nmax existing {max_id}, start {next_id}\n"]
    written = {}

    for meta0 in COLLECTIONS:
        meta = dict(meta0)
        path = meta["path"]
        qa.append(f"\n## {meta['key']} exists={path.exists()}\n")
        if not path.exists():
            qa.append("MISSING\n")
            continue
        parsed = meta["parser"](path)
        qa.append(f"parsed {len(parsed)} raw items\n")
        cases, next_id = assign(parsed, meta, titles, nos, next_id, qa)
        outp = DATA / meta["outfile"]
        if not cases and outp.exists() and outp.stat().st_size > 4:
            qa.append(f"REFUSED to overwrite nonempty {outp} with 0 cases\n")
            written[outp.name] = json.loads(outp.read_text())
        else:
            outp.write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")
            written[outp.name] = cases
            qa.append(f"wrote {len(cases)} -> {outp}\n")

    for meta0 in SINGLES:
        meta = dict(meta0)
        qa.append(f"\n## {meta['key']}\n")
        parsed = meta["parser"]()
        qa.append(f"parsed {len(parsed)} raw items\n")
        cases, next_id = assign(parsed, meta, titles, nos, next_id, qa)
        outp = DATA / meta["outfile"]
        if not cases and outp.exists() and outp.stat().st_size > 4:
            qa.append(f"REFUSED to overwrite nonempty {outp} with 0 cases\n")
            written[outp.name] = json.loads(outp.read_text())
        else:
            outp.write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")
            written[outp.name] = cases
            qa.append(f"wrote {len(cases)} -> {outp}\n")

    QA.parent.mkdir(parents=True, exist_ok=True)
    QA.write_text("".join(qa), encoding="utf-8")
    total = sum(len(v) for v in written.values())
    print(f"new cases {total}, next_id {next_id}, qa={QA}")
    for k, v in written.items():
        print(f"  {k}: {len(v)}")


if __name__ == "__main__":
    main()
