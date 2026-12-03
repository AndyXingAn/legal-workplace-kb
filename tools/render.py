#!/usr/bin/env python3
"""Render case JSON files into Markdown, index.json and cases/_index.md."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASES_DIR = ROOT / "cases"
DATA_DIR = ROOT / "tools" / "data"

FOOTER = (
    "> 本条目仅供普法科普与内容生产参考，不构成法律意见。"
    "个案情况不同，具体请咨询专业律师。请以官方原文为准。"
)

THEME_CN = {
    "layoff-compensation": "裁员赔偿与经济补偿",
    "forced-resignation": "变相逼退 / 恶意调岗",
    "probation": "试用期被辞退",
    "overtime-pay": "加班费取证与工时",
    "unsigned-contract": "不签劳动合同的双倍工资",
    "non-compete": "竞业限制",
    "workplace-bullying": "职场霸凌与职场性骚扰",
    "other": "其他高频劳动争议",
}


def md_list(items):
    if not items:
        return "- （暂无）"
    return "\n".join(f"- {x}" for x in items)


def render_case(c: dict) -> str:
    statutes = c.get("statutes") or []
    statute_line = "；".join(statutes) if statutes else "见正文"
    case_no = c.get("case_no") or "官方发布时未公布案号"
    court = c.get("court") or "官方发布时未公布具体审理法院或仲裁机构"
    tips = c.get("tips") or []
    angles = c.get("angles") or []
    tags = "、".join(c.get("tags") or [])
    date_line = c.get("decision_date") or "官方发布时未公布具体裁判 / 裁决日期"
    lines = [
        f"# {c['title']}",
        "",
        FOOTER,
        "",
        "| 字段 | 内容 |",
        "| --- | --- |",
        f"| 知识库编号 | {c['id']} |",
        f"| 主题分类 | {THEME_CN.get(c['theme'], c['theme'])} |",
        f"| 标签 | {tags} |",
        f"| 案件名称 | {c.get('parties') or c['title']} |",
        f"| 审理法院 / 处理机构 | {court} |",
        f"| 案号 | {case_no} |",
        f"| 裁判 / 裁决日期 | {date_line} |",
        f"| 官方发布日期 | {c.get('pub_date') or '见信源页面'} |",
        f"| 案例效力层级 | {c.get('source_type')} |",
        f"| 官方信源 | [{c.get('source_name')}]({c.get('source_url')}) |",
        f"| 相关法条 | {statute_line} |",
        "",
        "## 案情摘要",
        "",
        c["facts"].strip(),
        "",
        "## 争议焦点",
        "",
        c["issues"].strip(),
        "",
        "## 裁判要旨 / 处理结果",
        "",
        c["holding"].strip(),
        "",
        "## 对打工人的可操作提示",
        "",
        md_list(tips),
        "",
        "## 可做公众号选题的角度",
        "",
        md_list(angles),
        "",
        "## 收录说明",
        "",
        f"- 收录依据：已核验上述官方页面，摘要根据官方公布的基本案情、处理结果和典型意义改写，未粘贴裁判文书全文。",
        f"- 核验日期：2026-12-02（美国东部时间）。",
    ]
    if c.get("notes"):
        lines += ["", c["notes"].strip()]
    lines.append("")
    return "\n".join(lines)


def main():
    cases = []
    for p in sorted(DATA_DIR.glob("*.json")):
        data = json.loads(p.read_text())
        if isinstance(data, list):
            cases.extend(data)
        else:
            raise ValueError(p)
    # unique id check
    ids = [c["id"] for c in cases]
    if len(ids) != len(set(ids)):
        raise SystemExit(f"duplicate ids: {[i for i in ids if ids.count(i)>1]}")

    # wipe previously generated case md (keep folders)
    for theme in THEME_CN:
        d = CASES_DIR / theme
        d.mkdir(parents=True, exist_ok=True)
        for f in d.glob("lwkb-*.md"):
            f.unlink()

    index = []
    for c in cases:
        slug = c.get("slug") or c["id"]
        rel = f"cases/{c['theme']}/{c['id']}-{slug}.md"
        path = ROOT / rel
        path.write_text(render_case(c), encoding="utf-8")
        index.append({
            "id": c["id"],
            "title": c["title"],
            "tags": c.get("tags") or [],
            "case_no": c.get("case_no") or "官方发布时未公布案号",
            "date": c.get("pub_date") or c.get("decision_date") or "",
            "court": c.get("court") or "官方发布时未公布具体审理法院或仲裁机构",
            "path": rel,
            "source_url": c.get("source_url") or "",
            "theme": c["theme"],
            "source_type": c.get("source_type") or "",
        })

    (ROOT / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    # human index
    lines = [
        "# 案例总目录",
        "",
        f"本库第一批共收录 **{len(index)}** 条已核验官方出处的案例。分类计数见 README。条目按主题排列，同一主题内按官方发布日期、再按编号排列。",
        "",
        "> 这是普法科普与内容生产用知识库，不是法律意见；覆盖并非全部五年案例。",
        "",
    ]
    by_theme = {}
    for it in index:
        by_theme.setdefault(it["theme"], []).append(it)
    for theme, cn in THEME_CN.items():
        items = by_theme.get(theme, [])
        lines.append(f"## {cn}（{len(items)}）")
        lines.append("")
        if not items:
            lines.append("（本批暂无，待后续按 CONTRIBUTING.md 补充。）")
            lines.append("")
            continue
        for it in items:
            lines.append(
                f"- [{it['id']}]({it['path'].replace('cases/','')}) {it['title']}"
                f"（{it['date']}；{it['case_no']}）"
            )
        lines.append("")
    (CASES_DIR / "_index.md").write_text("\n".join(lines), encoding="utf-8")

    cnt = Counter(c["theme"] for c in cases)
    print(f"Rendered {len(cases)} cases")
    for k, v in cnt.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
