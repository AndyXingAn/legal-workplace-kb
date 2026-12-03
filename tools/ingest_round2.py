#!/usr/bin/env python3
"""Ingest official typ-case collections into tools/data JSON for render.py.

Only uses already-fetched official texts under /tmp/kb2. Does not invent
case numbers, courts, or holdings. Thin official excerpts are skipped.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tools" / "data"
TXT = Path("/tmp/kb2/txt")
QA = Path("/tmp/kb2/build/qa.md")

CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def squeeze_cjk(s: str) -> str:
    s = s.replace("\u3000", " ").replace("\xa0", " ")
    s = re.sub(r"[ \t]+", " ", s)
    # join CJK split by horizontal spaces only (do NOT eat newlines)
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r"([\u4e00-\u9fff])[ \t\xa0\u3000]+([\u4e00-\u9fff])", r"\1\2", s)
        s = re.sub(r"([\u4e00-\u9fff])[ \t\xa0\u3000]+([，。；：、（）《》]+)", r"\1\2", s)
        s = re.sub(r"([，。；：、（）《》]+)[ \t\xa0\u3000]+([\u4e00-\u9fff])", r"\1\2", s)
        s = re.sub(r"(\d)[ \t\xa0\u3000]+([年月日条款项号])", r"\1\2", s)
        s = re.sub(r"([年月日])[ \t\xa0\u3000]+(\d)", r"\1\2", s)
        s = re.sub(r"([年月日])[ \t\xa0\u3000]+([至到日])", r"\1\2", s)
    s = re.sub(r" +", " ", s)
    s = re.sub(r" *\n+ *", "\n", s)
    return s.strip()


def norm(s: str) -> str:
    s = s or ""
    s = re.sub(r"—\s*\d+\s*—", " ", s)
    s = re.sub(r"第\s*\d+\s*页", " ", s)
    s = squeeze_cjk(s)
    s = re.sub(r"\s+", " ", s).strip()
    s = s.strip("、；;，, ")
    return s


def cut_nav(s: str) -> str:
    for stop in [
        "版权所有", "主办：", "网站标识码", "扫一扫", "相关报道",
        "网站地图", "联系我们", "返回顶部", "打印本页",
    ]:
        i = s.rfind(stop)
        if i > 200 and i > len(s) * 0.7:
            s = s[:i]
    return s.strip()


STATUTE_RE = re.compile(r"《[^》]{2,40}》(?:第[一二三四五六七八九十百零〇0-9条条款、及和至到]+条(?:第[一二三四五六七八九十0-9]+款)?)?")


def statutes_from(text: str) -> list[str]:
    seen = []
    for m in STATUTE_RE.findall(text or ""):
        m = norm(m)
        if m and m not in seen and "习近平" not in m:
            seen.append(m)
    return seen[:8]


def theme_of(title: str, facts: str, holding: str, typ: str) -> tuple[str, list[str]]:
    blob = title + facts + holding + typ
    tags = []

    def add(*xs):
        for x in xs:
            if x not in tags:
                tags.append(x)

    theme = "other"
    # order: more specific first
    if any(k in blob for k in ["性骚扰", "职场霸凌", "欺凌", "人格权"]):
        theme = "workplace-bullying"
        add("职场霸凌" if "霸凌" in blob or "欺凌" in blob else "职场性骚扰")
    elif any(k in blob for k in ["竞业限制", "竞业协议"]):
        theme = "non-compete"
        add("竞业限制")
    elif "年休假" in title:
        theme = "other"
        add("年休假")
    elif any(k in title for k in ["试用期"]) and any(
        k in blob for k in ["试用期", "录用条件", "转正"]
    ):
        theme = "probation"
        add("试用期")
    elif any(k in blob for k in ["未订立书面劳动合同", "未签订书面劳动合同", "未签劳动合同", "二倍工资", "双倍工资", "第二倍工资"]):
        theme = "unsigned-contract"
        add("未签劳动合同", "二倍工资")
    elif any(k in blob for k in ["加班费", "加班工资", "超时加班", "隐形加班", "工时制度", "休息日线上"]):
        theme = "overtime-pay"
        add("加班费")
    elif any(k in blob for k in ["调岗", "调整工作岗位", "逼退", "强迫职工辞职", "降薪", "变更工作地点", "恶意调岗"]):
        # only primary if about forced change
        if any(k in title or k in blob for k in ["调岗", "调整工作岗位", "工作地点", "逼退", "降薪"]):
            theme = "forced-resignation"
            add("调岗" if "调岗" in blob or "调整工作岗位" in blob else "变相逼退")
    elif any(k in blob for k in ["经济补偿", "赔偿金", "违法解除", "违法终止", "末位淘汰", "代通知金"]):
        theme = "layoff-compensation"
        add("经济补偿" if "经济补偿" in blob else "违法解除赔偿金")

    # extra tags
    for k, tag in [
        ("工伤", "工伤"),
        ("社会保险", "社会保险"),
        ("社保", "社会保险"),
        ("平台", "平台用工"),
        ("骑手", "平台用工"),
        ("主播", "平台用工"),
        ("网约", "平台用工"),
        ("年休假", "年休假"),
        ("产假", "女职工权益"),
        ("孕期", "女职工权益"),
        ("育儿假", "休假"),
        ("超龄", "超龄用工"),
        ("退休", "超龄用工"),
        ("劳务派遣", "劳务派遣"),
        ("非全日制", "非全日制"),
        ("确认劳动关系", "劳动关系认定"),
        ("外包", "业务外包"),
        ("挂靠", "挂靠用工"),
    ]:
        if k in blob:
            add(tag)
    if not tags:
        add("劳动争议")
    return theme, tags[:6]


def tips_angles(theme: str, title: str, typ: str) -> tuple[list[str], list[str]]:
    typ_s = typ[:80] if typ else title
    tips = []
    if theme == "unsigned-contract":
        tips = [
            "入职尽快签书面劳动合同；合同到期后如果还在上班，记得催单位续签，并保留工资流水、考勤和工牌等证据。",
            "主张二倍工资注意仲裁时效：通常从应签而未签之日起算相关期间，不要拖到离职很久以后才主张。",
        ]
    elif theme == "probation":
        tips = [
            "试用期辞退，单位要证明不符合录用条件，且录用条件应事先明确并告知；口头说“试用期不合格”往往站不住。",
            "保存录用通知、岗位职责、考核表和沟通记录，被以试用期为由解除时这些材料很关键。",
        ]
    elif theme == "forced-resignation":
        tips = [
            "单位调岗、调地点或降薪，要看劳动合同怎么约定、是否履行协商程序、有没有侮辱性或针对性的安排。",
            "不要轻易写“个人原因离职”；如果是被迫走，尽量书面说明真实原因并保留调岗通知、工资变化和沟通记录。",
        ]
    elif theme == "overtime-pay":
        tips = [
            "加班费争议拼的是证据：打卡、排班、钉钉/企微记录、加班审批和工资条都要留。",
            "注意加班费基数怎么算，不要只看底薪；包薪制、综合工时也要对照制度是否合法审批和公示。",
        ]
    elif theme == "non-compete":
        tips = [
            "竞业限制主要约束负保密义务的人员，普通岗位被一刀切签竞业的，可依法主张不合理约定无效或调整。",
            "单位要按月付竞业补偿；长期不付，劳动者可依法解除竞业限制义务。违约金过高也可以请求调整。",
        ]
    elif theme == "workplace-bullying":
        tips = [
            "遇到职场性骚扰或欺凌，及时向单位投诉并保留聊天记录、邮件、同事证言；单位既要查处，也要保护受害人。",
            "实施骚扰的一方可能被合法解除；单位如果放任不管，也可能被认定未尽义务。",
        ]
    elif theme == "layoff-compensation":
        tips = [
            "被辞退先分清是合法解除还是违法解除：合法解除可能是N或N+1，违法解除才是2N，不要被口头“补偿一个固定数”糊弄。",
            "保存劳动合同、解除通知、工资流水和社保记录，算清工作年限和平均工资后再谈协议。",
        ]
    else:
        tips = [
            "劳动争议看事实和法律：合同怎么约定、实际怎么用工、单位制度是否合法公示，比口头说法更重要。",
            "发生争议注意一年仲裁时效，及时申请仲裁并保存合同、工资、考勤和沟通记录。",
        ]
    if typ_s and len(tips) < 3:
        tips.append("本案的官方典型意义提示：" + typ_s + "（详见官方原文）。")
    angles = [
        f"标题方向：《{title[:28]}》",
        "结构：先讲官方认定的关键事实，再落到劳动者可以怎么做、单位不能踩的红线。",
    ]
    return tips[:3], angles


def slugify(title: str, prefix: str) -> str:
    # short stable slug
    mapping = [
        ("二倍工资", "double-wage"),
        ("双倍工资", "double-wage"),
        ("竞业", "noncompete"),
        ("加班", "overtime"),
        ("试用期", "probation"),
        ("调岗", "transfer"),
        ("性骚扰", "harassment"),
        ("霸凌", "bullying"),
        ("工伤", "work-injury"),
        ("劳动关系", "employment-status"),
        ("主播", "anchor"),
        ("骑手", "rider"),
        ("年休假", "annual-leave"),
        ("经济补偿", "severance"),
        ("赔偿金", "illegal-dismissal"),
        ("女职工", "female-worker"),
        ("孕", "pregnancy"),
        ("产假", "maternity"),
        ("育儿假", "parental-leave"),
        ("超龄", "over-age"),
        ("外包", "outsourcing"),
        ("挂靠", "affiliation"),
        ("非全日制", "part-time"),
        ("派遣", "dispatch"),
        ("加班", "overtime"),
        ("解除", "dismissal"),
        ("录用", "offer"),
    ]
    parts = [prefix]
    for k, v in mapping:
        if k in title and v not in parts:
            parts.append(v)
        if len(parts) >= 4:
            break
    if len(parts) == 1:
        parts.append("labor-case")
    return "-".join(parts)[:70]


def extract_issue(text: str, title: str) -> str:
    for pat in [
        r"本案争议焦点是[，：:]?([^。]{6,120}。?)",
        r"本案的争议焦点是[，：:]?([^。]{6,120}。?)",
        r"争议焦点[是为]?[：:]?([^。]{6,120}。?)",
    ]:
        m = re.search(pat, text)
        if m:
            return norm(m.group(0) if "争议焦点是" in m.group(0) else m.group(1))
    # fallback to official title as the issue framing, clearly labeled
    return "官方发布以本案说明的问题：" + norm(title)


def split_by(text: str, pattern: str) -> list[dict]:
    """Return list of dicts: num, title, head, body."""
    matches = list(re.finditer(pattern, text, flags=re.M))
    out = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        gd = m.groupdict()
        out.append({
            "num": (gd.get("num") or "").strip(),
            "title": (gd.get("title") or "").strip(),
            "head": m.group(0),
            "body": text[m.end():end],
            "groups": gd,
        })
    return out


def section_map(body: str, heads: list[tuple[str, str]]) -> dict[str, str]:
    """heads: list of (key, regex). Split body into named sections."""
    idxs = []
    for key, pat in heads:
        m = re.search(pat, body)
        if m:
            idxs.append((m.start(), m.end(), key))
    idxs.sort()
    result = {}
    for i, (st, en, key) in enumerate(idxs):
        end = idxs[i + 1][0] if i + 1 < len(idxs) else len(body)
        result[key] = norm(body[en:end])
    return result


def cn_to_n(s: str) -> str:
    s = s.strip()
    if s.isdigit():
        return str(int(s))
    if s in CN_NUM:
        return str(CN_NUM[s])
    if s.startswith("十"):
        return "10"
    return s


# --------------- parsers ---------------

def parse_beijing(path: Path, year: str) -> list[dict]:
    t = cut_nav(path.read_text()).replace("\xa0", " ")
    idx = re.search(r"案例\s*1\s*[\.．]", t)
    t = t[idx.start():] if idx else t
    parts = split_by(t, r"(?P<head>案例\s*(?P<num>\d+)\s*[\.．、]\s*(?P<title>[^\n]+))")
    items = []
    for p in parts:
        if "案情简介" not in p["body"] and "基本案情" not in p["body"]:
            continue
        sec = section_map(p["body"], [
            ("facts", r"案情简介"),
            ("result", r"(裁决结果|处理结果|裁判结果|仲裁结果)"),
            ("analysis", r"(案例分析|案例评析|评析)"),
            ("typ", r"(典型意义|温馨提示|仲裁委提示)"),
        ])
        items.append({"n": p["num"], "title": norm(p["title"]), "sec": sec, "raw": p["body"]})
    return items


def parse_guizhou2023(path: Path) -> list[dict]:
    t = cut_nav(path.read_text())
    m = re.search(r"\n01\n", t)
    if m:
        t = t[m.start()+1:]
    parts = split_by(t, r"(?P<num>0[1-9]|10)\n(?P<title>[^\n─—]+?)\n?[─—－\-━]{1,}\n?(?P<hold>[^\n]+)")
    items = []
    for p in parts:
        if "基本案情" not in p["body"]:
            continue
        sec = section_map(p["head"] + "\n" + p["body"], [
            ("kw", r"关键词[：:]?"),
            ("facts", r"基本案情"),
            ("reason", r"裁判理由"),
            ("zhi", r"裁判要旨"),
            ("idx", r"关联索引"),
        ])
        sec["subtitle"] = norm(p["groups"].get("hold") or "")
        items.append({"n": str(int(p["num"])), "title": norm(p["title"]), "sec": sec, "raw": p["body"]})
    return items


def parse_guizhou2025(path: Path) -> list[dict]:
    t = cut_nav(path.read_text())
    idxs = [m.start() for m in re.finditer(r"案例一", t)]
    start = 0
    for i in idxs:
        if "基本案情" in t[i:i+800]:
            start = i
            break
    t = t[start:]
    parts = split_by(t, r"案例(?P<num>[一二三四五六七八九十])\n?(?P<title>[^\n]+)")
    items = []
    for p in parts:
        if "基本案情" not in (p["head"]+p["body"]):
            continue
        sec = section_map(p["head"] + "\n" + p["body"], [
            ("kw", r"关键词"),
            ("facts", r"基本案情"),
            ("reason", r"(裁判理由|处理结果|裁决结果|裁判结果)"),
            ("zhi", r"(裁判要旨|典型意义)"),
            ("idx", r"关联索引"),
        ])
        items.append({"n": cn_to_n(p["num"]), "title": norm(p["title"]), "sec": sec, "raw": p["body"]})
    return items


def parse_yunnan(path: Path) -> list[dict]:
    t = squeeze_cjk(re.sub(r"[—－-]\s*\d+\s*[—－-]", "\n", path.read_text()))
    m = re.search(r"案例\s*1\s*．", t)
    if m and "基本案情" in t[m.start():m.start()+500]:
        t = t[m.start():]
    else:
        idxs = [m.start() for m in re.finditer(r"案例\s*1[．.]", t)]
        start = 0
        for i in idxs:
            if "基本案情" in t[i:i+500]:
                start = i
                break
        t = t[start:]
    parts = split_by(t, r"案例\s*(?P<num>\d+)\s*[．.]\s*(?P<title>.+?)(?=\n|基本案情)")
    items = []
    for p in parts:
        if "……" in p["title"] or "...." in p["title"] or "基本案情" not in (p["head"]+p["body"])[:400]:
            continue
        if "基本案情" not in p["body"] and "基本案情" not in p["head"]:
            continue
        sec = section_map(p["head"] + "\n" + p["body"], [
            ("facts", r"基本案情"),
            ("result", r"处理结果"),
            ("analysis", r"案例分析"),
            ("typ", r"典型意义"),
        ])
        # join wrapped title lines before 基本案情
        rest = p["body"].split("基本案情", 1)[0]
        title = norm(p["title"] + rest)
        items.append({"n": str(int(p["num"])), "title": title, "sec": sec, "raw": p["body"]})
    return items


def parse_tianjin(path: Path) -> list[dict]:
    t = squeeze_cjk(path.read_text())
    idxs = [m.start() for m in re.finditer(r"案例\s*1[．.]", t)]
    start = 0
    for i in idxs:
        if "基本案情" in t[i:i+500]:
            start = i
            break
    t = t[start:]
    parts = split_by(t, r"案例\s*(?P<num>\d+)\s*[．.]\s*(?P<title>[^\n]{8,120})")
    items = []
    seen=set()
    for p in parts:
        if "基本案情" not in (p["head"]+p["body"])[:500]:
            continue
        title = re.sub(r"[…·.．]{2,}.*", "", norm(p["title"])).strip()
        if "……" in p["title"] or "...." in p["title"]:
            continue
        if p["num"] in seen:
            continue
        seen.add(p["num"])
        sec = section_map(p["head"] + "\n" + p["body"], [
            ("facts", r"基本案情"),
            ("req", r"申请人请求"),
            ("result", r"处理结果"),
            ("analysis", r"案例分析"),
            ("typ", r"典型意义"),
        ])
        items.append({"n": str(int(p["num"])), "title": title, "sec": sec, "raw": p["body"]})
    return items


def parse_suzhou(path: Path) -> list[dict]:
    t = cut_nav(path.read_text())
    idxs = [m.start() for m in re.finditer(r"案例一", t)]
    start = 0
    for i in idxs:
        if "基本案情" in t[i:i+800]:
            start = i
            break
    t = t[start:]
    parts = split_by(t, r"案例(?P<num>[一二三四五六七八九十])\n(?P<title>[^\n]+)")
    items = []
    for p in parts:
        if "基本案情" not in (p["head"]+p["body"]):
            continue
        sec = section_map(p["head"] + "\n" + p["body"], [
            ("cno", r"案号索引[：:]"),
            ("facts", r"基本案情[：:]?"),
            ("result", r"(裁决结果|裁判结果|处理结果)[：:]?"),
            ("typ", r"典型意义[：:]?"),
        ])
        cno = ""
        m = re.search(r"案号索引[：:]\s*([^\n]+)", p["head"]+"\n"+p["body"])
        if m:
            cno = norm(m.group(1))
            sec["cno"] = cno
        items.append({"n": cn_to_n(p["num"]), "title": norm(p["title"]), "sec": sec, "raw": p["body"]})
    return items


def parse_wuxi(path: Path) -> list[dict]:
    t = cut_nav(path.read_text())
    idxs = [m.start() for m in re.finditer(r"案例一", t)]
    start = 0
    for i in idxs:
        if "案情简介" in t[i:i+800] or "【案情简介】" in t[i:i+800]:
            start = i
            break
    t = t[start:]
    parts = split_by(t, r"案例(?P<num>[一二三四五六七八九十])\n(?P<title>[^\n【]+)")
    items = []
    for p in parts:
        if "案情简介" not in (p["head"]+p["body"]):
            continue
        sec = section_map(p["head"] + "\n" + p["body"], [
            ("facts", r"【?案情简介】?"),
            ("result", r"【?(裁决结果|裁判结果|处理结果)】?"),
            ("typ", r"【?典型意义】?"),
        ])
        items.append({"n": cn_to_n(p["num"]), "title": norm(p["title"]), "sec": sec, "raw": p["body"]})
    return items


def parse_zhuhai(path: Path) -> list[dict]:
    t = cut_nav(path.read_text())
    m = re.search(r"\n01\n", t)
    if m:
        t = t[m.start()+1:]
    parts = split_by(t, r"(?P<num>0[1-9]|10)\n(?P<title>[^\n]+)\n(?:——(?P<parties>[^\n]+)\n)?")
    items = []
    for p in parts:
        if "基本案情" not in (p["head"]+p["body"]):
            continue
        sec = section_map(p["head"] + "\n" + p["body"], [
            ("facts", r"基本案情"),
            ("result", r"(裁判结果|处理结果|裁决结果)"),
            ("typ", r"典型意义"),
        ])
        parties = norm(p["groups"].get("parties") or "")
        if parties:
            sec["parties"] = parties
        items.append({"n": str(int(p["num"])), "title": norm(p["title"]), "sec": sec, "raw": p["body"]})
    return items


def parse_gzcourt(path: Path) -> list[dict]:
    t = cut_nav(path.read_text())
    toc = {}
    for m in re.finditer(r"案例([一二三四五六七八九十])：\n([^\n]+)\n——\n([^\n]+)", t):
        toc[cn_to_n(m.group(1))] = (norm(m.group(2)), norm(m.group(3)))
    matches = list(re.finditer(r"一、\s*基本案情", t))
    items = []
    for i, m in enumerate(matches):
        end = matches[i+1].start() if i+1 < len(matches) else len(t)
        body = t[m.start():end]
        pre = t[max(0, m.start()-300):m.start()]
        parties, subtitle = "", ""
        pm = re.search(r"([^\n]{4,40}(?:劳动争议|劳动纠纷|人事争议)[^\n]*)\n——\n([^\n]+)\s*$", pre)
        if pm:
            parties, subtitle = norm(pm.group(1)), norm(pm.group(2))
        key = str(i+1)
        if key in toc:
            parties = parties or toc[key][0]
            subtitle = subtitle or toc[key][1]
        title = subtitle or parties or f"广州法院2025年劳动争议典型案例之{key}"
        sec = section_map(body, [
            ("facts", r"一、\s*基本案情"),
            ("result", r"二、\s*(裁判结果|化解方法|处理结果)"),
            ("typ", r"三、\s*典型意义"),
        ])
        if parties:
            sec["parties"] = parties
        items.append({"n": key, "title": title, "sec": sec, "raw": body, "parties": parties})
    return items


def to_case(meta: dict, parsed: dict) -> dict | None:
    sec = parsed["sec"]
    facts = sec.get("facts") or ""
    result = sec.get("result") or sec.get("reason") or ""
    typ = sec.get("typ") or sec.get("zhi") or ""
    analysis = sec.get("analysis") or sec.get("reason") or ""
    title = re.sub(r"(基本案情|处理结果|案情简介)$", "", parsed["title"]).strip() or parsed["title"]
    if len(facts) < 60:
        return None
    holding_parts = []
    if result:
        holding_parts.append(result)
    # add short analysis conclusion if not already included
    if analysis and analysis not in (result or "") and len(analysis) > 40:
        # take up to 400 chars of analysis to avoid dumping all
        extra = analysis if len(analysis) <= 500 else analysis[:500] + "……（分析部分已压缩，详见官方原文）"
        if extra not in "".join(holding_parts):
            holding_parts.append(extra)
    if typ and typ not in "".join(holding_parts) and not result:
        holding_parts.append("官方裁判要旨 / 典型意义：" + typ)
    holding = norm(" ".join(holding_parts))
    if len(holding) < 30:
        return None
    issue_src = " ".join([sec.get("issue") or "", analysis, result, title])
    issues = sec.get("issue") or extract_issue(issue_src + analysis, title)
    theme, tags = theme_of(title, facts, holding, typ)
    tips, angles = tips_angles(theme, title, typ)
    statutes = statutes_from(" ".join([facts, result, analysis, typ, sec.get("idx") or ""]))
    parties = sec.get("parties") or parsed.get("parties") or ""
    if not parties:
        # if title looks like 某某诉某某案, use it
        if re.search(r"(诉|与).{1,30}(案|纠纷)", title):
            parties = title
        else:
            parties = title
    case_no = sec.get("cno") or meta.get("default_case_no") or "官方发布时未公布案号"
    court = meta.get("court")
    # try catch court name in result
    cm = re.search(r"([\u4e00-\u9fff]{2,15}(?:人民法院|劳动人事争议仲裁委员会|仲裁委员会|仲裁委))", result + facts)
    if cm:
        court = cm.group(1) + "（据官方发布文本）"
    notes = meta.get("notes")
    rec = {
        "id": None,  # filled later
        "slug": slugify(title, meta["slug_prefix"] + parsed["n"].zfill(2)),
        "title": title[:80],
        "parties": parties[:80],
        "theme": theme,
        "tags": tags,
        "court": court,
        "case_no": case_no,
        "decision_date": "官方发布时未公布具体裁判 / 裁决日期",
        "pub_date": meta["pub_date"],
        "source_type": meta["source_type"],
        "source_name": meta["source_name"],
        "source_url": meta["source_url"],
        "statutes": statutes,
        "facts": facts if len(facts) <= 900 else facts[:900] + "……（案情已按官方文本压缩，详见官方原文）",
        "issues": issues[:200],
        "holding": holding if len(holding) <= 900 else holding[:900] + "……（要旨已按官方文本压缩，详见官方原文）",
        "tips": tips,
        "angles": angles,
    }
    if notes:
        rec["notes"] = notes
    if typ and "须核对" not in holding:
        rec.setdefault("notes", "")
    return rec


META = {
    "bj2021": {
        "path": TXT / "bj2021.txt",
        "parser": "beijing",
        "year": "2021",
        "pub_date": "2021-11-05",
        "court": "北京市劳动人事争议仲裁机构（官方发布未一律列明具体仲裁委名称）",
        "source_type": "北京市人力资源和社会保障局发布的劳动人事争议仲裁典型案例（2021年）",
        "source_name": "2021年北京市劳动人事争议仲裁十大典型案例｜北京市人力资源和社会保障局",
        "source_url": "https://rsj.beijing.gov.cn/bm/ztzl/dxal/202111/t20211105_2529673.html",
        "slug_prefix": "bj21-",
        "notes": "说明：官方发布日期为2021-11-05，略早于知识库起始窗口2021-12，因属连续年度官方典型案例并与首批超时加班典型案例的收录口径一致，故予收录并标明发布日期。",
        "outfile": "07-bj2021.json",
    },
    "bj2022": {
        "path": TXT / "bj2022.txt",
        "parser": "beijing",
        "year": "2022",
        "pub_date": "2022-12-22",
        "court": "北京市劳动人事争议仲裁机构（官方发布未一律列明具体仲裁委名称）",
        "source_type": "北京市人力资源和社会保障局发布的劳动人事争议仲裁典型案例（2022年）",
        "source_name": "2022年北京市劳动人事争议仲裁典型案例｜北京市人力资源和社会保障局",
        "source_url": "https://rsj.beijing.gov.cn/bm/ztzl/dxal/202212/t20221222_2882841.html",
        "slug_prefix": "bj22-",
        "outfile": "07-bj2022.json",
    },
    "bj2023": {
        "path": TXT / "bj2023.txt",
        "parser": "beijing",
        "year": "2023",
        "pub_date": "2023-12-29",
        "court": "北京市劳动人事争议仲裁机构（官方发布未一律列明具体仲裁委名称）",
        "source_type": "北京市人力资源和社会保障局发布的劳动人事争议仲裁典型案例（2023年）",
        "source_name": "2023年北京市劳动人事争议仲裁典型案例｜北京市人力资源和社会保障局",
        "source_url": "https://rsj.beijing.gov.cn/bm/ztzl/dxal/202312/t20231229_3518105.html",
        "slug_prefix": "bj23-",
        "outfile": "07-bj2023.json",
    },
    "gz2023": {
        "path": TXT / "gz2023_flow.txt" if (TXT / "gz2023_flow.txt").exists() else TXT / "gz2023.txt",
        "parser": "gz2023",
        "pub_date": "2024-07-30",
        "court": "贵州省人民法院（官方发布未一律列明具体法院名称）",
        "source_type": "贵州省高级人民法院发布的2023年度劳动人事争议纠纷典型案例（安顺市人社局官网转载）",
        "source_name": "贵州高院发布“2023年度劳动人事争议纠纷典型案例”｜安顺市人社局转载贵州高院官网",
        "source_url": "https://rsj.anshun.gov.cn/newsite/zwgk/zdlyxxgk/ldgx/202408/t20240819_85404561.html",
        "slug_prefix": "gz23-",
        "outfile": "08-gz2023.json",
    },
    "gz2025": {
        "path": TXT / "gz2025_flow.txt" if (TXT / "gz2025_flow.txt").exists() else TXT / "gz2025.txt",
        "parser": "gz2025",
        "pub_date": "2025-04-30",
        "court": "贵州省人民法院或劳动人事争议仲裁机构（以官方各案表述为准）",
        "source_type": "贵州省高级人民法院、贵州省人力资源和社会保障厅联合发布的劳动人事争议典型案例（2025）",
        "source_name": "贵州省劳动人事争议典型案例（2025）｜贵州省人力资源和社会保障厅",
        "source_url": "https://rst.guizhou.gov.cn/zwgk/zdlyxx/qsldrszyzcjg/202504/t20250430_87609446.html",
        "slug_prefix": "gz25-",
        "outfile": "08-gz2025.json",
    },
    "yn2025": {
        "path": TXT / "yn2025pdf.txt",
        "parser": "yunnan",
        "pub_date": "2025-06-30",
        "court": "云南省劳动人事争议仲裁机构或人民法院（官方发布未一律列明具体名称）",
        "source_type": "云南省人力资源和社会保障厅、云南省高级人民法院联合发布的劳动人事争议典型案例（2025）",
        "source_name": "劳动人事争议典型案例（2025）｜云南省人力资源和社会保障厅官方PDF",
        "source_url": "https://zwfw.hrss.yn.gov.cn/Uploads/NewsPhoto/2025-07-02/a953e8ac-a697-4ed8-975e-f6570c3066a4.pdf",
        "slug_prefix": "yn25-",
        "outfile": "09-yn2025.json",
        "notes": "说明：信源为云南省人社厅官网发布的官方PDF文本。PDF自动提取存在断行，摘要已做空格合并，细节以PDF原文为准。",
    },
    "tj2024": {
        "path": TXT / "tj2024.txt",
        "parser": "tianjin",
        "pub_date": "2024-06-03",
        "court": "天津市劳动人事争议仲裁机构（官方发布未一律列明具体仲裁委名称）",
        "source_type": "天津市人力资源和社会保障局、天津市高级人民法院联合发布的劳动人事争议典型案例（津人社局函〔2024〕30号）",
        "source_name": "市人社局市高级人民法院关于联合发布劳动人事争议典型案例的通知（附件）｜天津市人社局",
        "source_url": "https://hrss.tj.gov.cn/zhengwugongkai/zhengcezhinan/zxwjnew/202406/t20240606_6643892.html",
        "slug_prefix": "tj24-",
        "outfile": "10-tj2024.json",
    },
    "tj2025": {
        "path": TXT / "tj2025.txt",
        "parser": "tianjin",
        "pub_date": "2025-04-30",
        "court": "天津市劳动人事争议仲裁机构或人民法院（以官方各案表述为准）",
        "source_type": "天津市人力资源和社会保障局、天津市高级人民法院联合发布的劳动人事争议典型案例（津人社局函〔2025〕21号）",
        "source_name": "市人社局市高级人民法院关于联合发布劳动人事争议典型案例的通知（附件）｜天津市人社局",
        "source_url": "https://hrss.tj.gov.cn/zhengwugongkai/zhengcezhinan/zxwjnew/202504/t20250430_6923146.html",
        "slug_prefix": "tj25-",
        "outfile": "10-tj2025.json",
    },
    "sz2023": {
        "path": TXT / "szhr2023.txt",
        "parser": "suzhou",
        "pub_date": "2024-04-28",
        "court": "苏州市劳动人事争议仲裁机构或人民法院（以官方各案表述为准）",
        "source_type": "苏州市人力资源和社会保障局、苏州市中级人民法院联合发布的2023年度劳动人事争议裁审衔接十大典型案例",
        "source_name": "2023年度苏州市劳动人事争议裁审衔接十大典型案例｜苏州市人力资源和社会保障局",
        "source_url": "https://hrss.suzhou.gov.cn/jsszhrss/zxdt/202404/b8ea479d98414729a44ddd277a966e09.shtml",
        "slug_prefix": "sz23-",
        "outfile": "11-sz2023.json",
    },
    "wx2023": {
        "path": TXT / "wx2023_flow.txt",
        "parser": "wuxi",
        "pub_date": "2024-04-29",
        "court": "无锡市中级人民法院或无锡市劳动人事争议仲裁机构（以官方各案表述为准）",
        "source_type": "无锡市中级人民法院、无锡市人力资源和社会保障局发布的2023年度无锡地区劳动人事争议十大典型案例",
        "source_name": "2023年度无锡地区劳动人事争议十大典型案例｜无锡市中级人民法院",
        "source_url": "https://zy.wxfy.gov.cn/article/detail/2024/04/id/7921096.shtml",
        "slug_prefix": "wx23-",
        "outfile": "11-wx2023.json",
    },
    "zh2024": {
        "path": TXT / "zh2024_flow.txt",
        "parser": "zhuhai",
        "pub_date": "2025-04-29",
        "court": "珠海市中级人民法院（据官方发布；具体审级以原文为准）",
        "source_type": "珠海市中级人民法院发布的2024年度劳动争议十大典型案例（珠海市人社局官网转载）",
        "source_name": "珠海中院发布2024年度劳动争议十大典型案例｜珠海市人力资源和社会保障局",
        "source_url": "https://zhrsj.zhuhai.gov.cn/ywzl/ldgx/ldgx/content/post_3792759.html",
        "slug_prefix": "zh24-",
        "outfile": "11-zh2024.json",
    },
    "gzcourt2025": {
        "path": TXT / "gzcourt2025_flow.txt",
        "parser": "gzcourt",
        "pub_date": "2025-04-30",
        "court": "广州市中级人民法院或辖区法院（以官方各案表述为准）",
        "source_type": "广州市中级人民法院发布的2025年劳动争议典型案例",
        "source_name": "广州市中级人民法院2025年劳动争议典型案例｜广州法院网",
        "source_url": "https://www.gzcourt.gov.cn/yqfkdt/ck597/2025/10/17181128593.html",
        "slug_prefix": "gzc25-",
        "outfile": "11-gzcourt2025.json",
    },
}

PARSERS = {
    "beijing": lambda p, m: parse_beijing(p, m.get("year", "")),
    "gz2023": lambda p, m: parse_guizhou2023(p),
    "gz2025": lambda p, m: parse_guizhou2025(p),
    "yunnan": lambda p, m: parse_yunnan(p),
    "tianjin": lambda p, m: parse_tianjin(p),
    "suzhou": lambda p, m: parse_suzhou(p),
    "wuxi": lambda p, m: parse_wuxi(p),
    "zhuhai": lambda p, m: parse_zhuhai(p),
    "gzcourt": lambda p, m: parse_gzcourt(p),
}


def existing_index():
    idx = json.loads((ROOT / "index.json").read_text())
    titles = {norm(x["title"]) for x in idx}
    nos = {x["case_no"] for x in idx if x.get("case_no") and "未公布" not in x["case_no"]}
    max_id = max(int(x["id"].split("-")[1]) for x in idx)
    return titles, nos, max_id


def main():
    titles, nos, max_id = existing_index()
    qa = []
    next_id = max_id + 1
    written = {}
    for key, meta in META.items():
        path = meta["path"]
        qa.append(f"\n## {key}  {path} exists={path.exists()}\n")
        if not path.exists():
            qa.append("MISSING FILE\n")
            continue
        try:
            parsed_list = PARSERS[meta["parser"]](path, meta)
        except Exception as ex:
            qa.append(f"PARSER ERROR: {ex}\n")
            print(f"PARSER ERROR {key}: {ex}")
            continue
        qa.append(f"parsed {len(parsed_list)} raw items\n")
        cases = []
        for p in parsed_list:
            rec = to_case(meta, p)
            status = "OK"
            if rec is None:
                status = "SKIP_THIN"
                qa.append(f"- #{p.get('n')} {p.get('title','')[:40]}  facts={len(p['sec'].get('facts') or '')}  **{status}**\n")
                continue
            # dedup
            if norm(rec["title"]) in titles:
                status = "SKIP_DUP_TITLE"
                qa.append(f"- #{p.get('n')} {rec['title'][:40]}  **{status}**\n")
                continue
            if rec["case_no"] in nos:
                status = "SKIP_DUP_NO"
                qa.append(f"- #{p.get('n')} {rec['title'][:40]}  **{status}**\n")
                continue
            rec["id"] = f"lwkb-{next_id:03d}"
            next_id += 1
            titles.add(norm(rec["title"]))
            if "未公布" not in rec["case_no"]:
                nos.add(rec["case_no"])
            cases.append(rec)
            qa.append(
                f"- {rec['id']} #{p.get('n')} [{rec['theme']}] {rec['title'][:50]}  "
                f"facts={len(rec['facts'])} holding={len(rec['holding'])} case_no={rec['case_no'][:20]}\n"
            )
        written[meta["outfile"]] = cases
        outp = DATA / meta["outfile"]
        outp.write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")
        qa.append(f"wrote {len(cases)} -> {outp}\n")
    QA.write_text("".join(qa), encoding="utf-8")
    total = sum(len(v) for v in written.values())
    print(f"new cases {total}, next_id would be {next_id}, qa={QA}")
    for k, v in written.items():
        print(f"  {k}: {len(v)}")


if __name__ == "__main__":
    main()
