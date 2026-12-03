#!/usr/bin/env python3
"""Ingest 多元解纷案例库 workplace/labor cases into the knowledge base.

Does not overwrite existing lwkb-*.md files. Does not push to GitHub.
New ids start at lwkb-384.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASES_DIR = ROOT / "cases"
DATA_DIR = ROOT / "tools" / "data"
JSONL = DATA_DIR / "duoyuan-jieffen-labor.jsonl"
OUT_JSON = DATA_DIR / "33-duoyuan-jieffen.json"
VERIFY_DATE = "2026-12-03（美国东部时间）"
START_N = 384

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

SOURCE_TYPE = "人民法院多元解纷案例库入库案例"

INCLUDE_CAUSES = {
    "劳动争议",
    "劳动合同纠纷",
    "社会保险纠纷",
    "劳务合同纠纷",
    "辞退纠纷",
    "侵害商业秘密纠纷",
    "行政确认",
}

# Explicit include even if 案由 is outside the usual set
FORCE_INCLUDE = {
    "D2026-161-1-137-1201",  # 服务合同纠纷，标题和要旨含员工/劳务合同
    "D2026-161-1-115-470",  # 建设工程合同纠纷，要旨明确农民工讨薪
}

# Borderline 案由 skipped after review (report these)
SKIP_BORDERLINE = {
    "D2026-161-1-084-098": (
        "买卖合同纠纷",
        "罗某等2000余人与某商管公司买卖合同等纠纷调解案",
        "要旨以大型商超撤场引发的买卖合同等系列纠纷为主，虽提及总工会与人社局促推劳务合同纠纷一并化解，但未清楚展开职场或劳动事实；官方案由为买卖合同纠纷，不予收录。",
    ),
    "D2026-161-1-504-590": (
        "侵权责任纠纷",
        "崔某与黄某侵权责任纠纷调解案",
        "要旨为同胞兄弟因共有危房拆除引发的侵权责任纠纷，文中“经济补偿”指财产损失补偿，不是劳动经济补偿，不属于职场或劳动争议。",
    ),
}

EXCLUDE_CAUSES = {
    "排除妨害纠纷",
    "离婚纠纷",
    "相邻关系纠纷",
    "商标权权属、侵权纠纷",
    "租赁合同纠纷",
    "房屋买卖合同纠纷",
    "同居关系纠纷",
    "遗嘱继承纠纷",
    "合伙合同纠纷",
    "产品责任纠纷",
    "船舶触碰损害责任纠纷",
}

# Same dispute already in the KB under a different official identifier
# (人社部与最高法联合典型案例被多元解纷案例库再次收录)
SKIP_DUP = {
    "D2025-356-2-186-007": ("lwkb-002", "张某与某科技公司劳动人事争议（放弃加班费协议）"),
    "D2025-356-2-186-008": ("lwkb-004", "周某与某汽车服务公司劳动人事争议（包薪制加班费）"),
    "D2025-356-2-186-006": ("lwkb-005", "张某与某报刊公司劳动人事争议（未经协商增加工作任务）"),
    "D2025-356-2-186-003": ("lwkb-023", "刘某与某信息技术公司劳动人事争议（第三批，网约货车/平台劳动管理）"),
    "D2025-356-2-186-004": ("lwkb-024", "徐某与某科技公司劳动人事争议（第三批典型案例2，网约配送员）"),
    "D2025-356-2-186-001": ("lwkb-025", "何某与两家公司劳动人事争议（第三批典型案例3，外包配送员）"),
    "D2025-356-2-186-005": ("lwkb-026", "孙某与某物流公司劳动人事争议（第三批典型案例4，个体工商户《项目承包协议》）"),
}

# Manual theme for cases where keyword rules could mis-fire
THEME_OVERRIDE = {
    "D2026-161-1-490-1175": "layoff-compensation",  # 关店跨门店调岗，要旨核心是经济补偿/解除责任
    "D2026-161-1-490-1044": "layoff-compensation",  # 停产，示范判决明确经济补偿基数等
    "D2026-161-1-490-1027": "layoff-compensation",  # 违法解除为主，竞业为关联请求，不拆条
    "D2026-161-1-490-1008": "other",  # 未参保工伤保险待遇
    "D2026-161-1-490-888": "layoff-compensation",  # 拖欠工资和经济补偿金；未签合同是并存问题
    "D2026-161-1-490-658": "layoff-compensation",  # 项目终止经营调整，涉及调岗与经济补偿
    "D2026-161-1-490-363": "other",  # 拖欠工资为主
    "D2026-161-1-490-262": "layoff-compensation",  # 欠薪、停缴社保并解除劳动合同
    "D2026-161-1-490-236": "layoff-compensation",  # 解除时未按约支付经济补偿
    "D2026-161-1-490-025": "layoff-compensation",  # 停业拖欠工资、拒付经济补偿
    "D2025-161-1-490-1014": "other",  # 工伤后确认劳动关系
    "D2025-161-1-490-743": "layoff-compensation",  # 经济性裁员
    "D2025-161-1-490-481": "layoff-compensation",  # 停工停产引发解除
    "D2024-161-1-490-053": "forced-resignation",  # 搬离生产线后调岗引发集体争议
    "D2026-161-1-186-783": "layoff-compensation",  # 调解重点是经济补偿金正当性
    "D2026-161-1-186-770": "layoff-compensation",  # 破产重整经济性裁员经济补偿不到位
    "D2026-161-1-186-463": "other",  # 转制后不想解除，结果是重签合同
    "D2026-161-1-186-248": "layoff-compensation",  # 拖欠经济补偿金和加班工资，主分类取经济补偿，加班费作标签
    "D2026-161-1-186-037": "layoff-compensation",  # 经营困难裁员后经济补偿
    "D2025-161-1-186-894": "layoff-compensation",  # 违法解除
    "D2025-161-1-186-623": "layoff-compensation",  # 违法解除，混同用工
    "D2025-161-1-186-605": "layoff-compensation",  # 离职后经济补偿
    "D2025-161-1-186-586": "layoff-compensation",  # 远距离搬迁，经济补偿金额争议
    "D2025-161-1-186-437": "layoff-compensation",  # 辞退
    "D2025-161-1-186-197": "other",  # 欠薪
    "D2025-161-1-186-162": "other",  # 追索劳动报酬；竞业只在事后整改建议中出现
    "D2024-161-1-186-042": "layoff-compensation",  # 企业关停，伴有孕产权益
    "D2024-161-1-186-002": "other",  # 新就业形态企业转制
    "D2025-161-1-192-021": "layoff-compensation",  # 电商集体裁员辞退
    "D2026-161-1-176-440": "other",  # 商业秘密与劳动仲裁交织，不硬塞进竞业限制
    "D2026-161-1-007-213": "other",  # 工伤保险资格认定行政确认
    "D2026-161-1-137-1201": "other",  # 托管闭店退费并拖欠劳务报酬
    "D2026-161-1-115-470": "other",  # 建设工程分包农民工讨薪
}

CURATED_TITLES = {
    "D2026-161-1-490-1175": "连锁超市关闭门店并跨门店调岗时，应依法厘清解除后的经济补偿责任，并可通过诉调对接调解化解",
    "D2026-161-1-490-1044": "企业停产引发批量劳动争议时，可用示范判决统一停工停产工资和经济补偿计算规则后再批量调解",
    "D2026-161-1-490-1027": "因违法解除牵出竞业限制等关联请求的，可通过工会诉调对接一揽子化解，不必理解成多起独立纠纷",
    "D2026-161-1-490-1008": "用人单位未缴社保时发生工伤的，工伤保险待遇争议可通过调解及时保障救治和补偿",
    "D2026-161-1-490-888": "园区企业同时出现未签合同、欠薪、欠缴社保并拖欠经济补偿的，可结合普法与调解促成兑现",
    "D2026-161-1-490-658": "项目终止、经营调整引发调岗与经济补偿争议时，可通过法院与工会联动示范调解批量化解",
    "D2026-161-1-490-363": "大规模欠薪时，可通过法院、工会、人社、司法行政和检察联动固定财产并核清经济补偿后兑付",
    "D2026-161-1-490-262": "物流企业拖欠工资、停缴社保并解除合同的，可通过多方调解一并处理薪酬、社保和解除后果",
    "D2026-161-1-490-236": "解除劳动关系时未按约支付经济补偿的，可通过调解在保障工人基本权利与企业继续经营之间取得兑付方案",
    "D2026-161-1-490-025": "企业停止经营过程中拖欠工资、拒付经济补偿的，属于集体劳动争议，应及时调解避免矛盾激化",
    "D2025-161-1-490-1014": "因工伤事故发生劳动关系确认争议的，可通过调解先把法律关系和后续赔偿路径理清",
    "D2025-161-1-490-743": "经济性裁员引发的集体劳动争议，可通过调解兼顾劳动者权益和企业后续经营",
    "D2025-161-1-490-481": "用人单位停工停产进而解除劳动合同的，可通过调解处理群体性解除争议",
    "D2024-161-1-490-053": "企业搬离生产线后对劳动者调岗引发集体争议的，应及时纳入多元调解避免矛盾扩散",
    "D2026-161-1-186-783": "小微企业劳动合同纠纷中，可通过综治平台联动厘清经济补偿并借鉴分期支付促成履行",
    "D2026-161-1-186-770": "企业破产重整中经济性裁员却未到位支付经济补偿的，可通过批量调解推动补偿实质兑现",
    "D2026-161-1-186-463": "企业转制后工人不愿解除合同的，可通过调解促成重新订立合同，而不必一判了之",
    "D2026-161-1-186-248": "同时拖欠经济补偿金和加班工资的，可通过跨区域联动调解处理集体讨薪",
    "D2026-161-1-186-037": "因经营困难裁员后就经济补偿发生争议的，应及时调解避免影响劳动关系稳定",
    "D2025-161-1-186-894": "企业违法解除劳动合同的，可通过调解处理解除后果，不必一律等待裁判",
    "D2025-161-1-186-623": "违法解除同时涉及连续用工、混同用工和社保混缴的，可通过调解把多方主体责任一并理清",
    "D2025-161-1-186-605": "劳动者离职后就经济补偿发生争议的，可通过调解明确补偿是否应支付及如何兑付",
    "D2025-161-1-186-586": "企业远距离搬迁引发补偿金额争议的，可通过商会与诉调对接促成经济补偿兑付",
    "D2025-161-1-186-437": "用人单位辞退劳动者引发劳动合同纠纷的，可通过调解处理解除争议",
    "D2025-161-1-186-197": "机械、科技企业拖欠工资并可能涉及经济补偿的，可通过调解降低劳动者拿不到钱的风险",
    "D2025-161-1-186-162": "销售公司拖欠劳动报酬的，可通过调解追索工资，并督促企业整改合同和竞业约定不规范等问题",
    "D2024-161-1-186-042": "企业关停引发劳动合同纠纷且涉及孕产妇权益的，调解时应同步关注女职工特殊保护",
    "D2024-161-1-186-002": "新就业形态企业转制引发网约车司机劳动争议的，可分情形调解，避免因举证困难使权利落空",
    "D2025-161-1-192-021": "电商企业集体裁员引发辞退争议的，可通过法院、仲裁与工会联动做示范调解和裁审衔接",
    "D2026-161-1-176-440": "商业秘密纠纷与劳动仲裁交织时，应先固定秘密范围，再争取一揽子调解，避免只处理其中一面",
    "D2026-161-1-007-213": "工伤保险资格认定行政争议与民事赔偿交叉时，可通过法院与仲裁联动实现撤诉并调解赔偿",
    "D2026-161-1-137-1201": "校外托管机构闭店既有退费争议又有拖欠员工劳务报酬的，可通过一揽子调解同时保护消费者和劳动者",
    "D2026-161-1-115-470": "建设工程劳务分包导致农民工讨薪时，可突破“先结清工程款再发工资”的思路，促成垫资直达农民工账户",
    "D2025-356-1-186-002": "集体讨薪可依托综治中心“调援裁诉”一站式机制，把调解、援助、仲裁和诉讼衔接起来",
    "D2025-356-1-186-001": "涉及数百上千名劳动者的集体劳动争议，可由人社部门先行收案并做深源头调解",
    "D2025-711-1-187-001": "农电体制改革遗留的养老保险待遇争议，可通过法院、工会与人社“总对总”对接促成调解协议实际履行",
    "D2026-161-1-490-1215": "公司经营困难欠薪时，可通过最高法与人社部、全总“总对总”在线诉调对接，在护企与保工资之间促成兑现",
    "D2024-161-1-186-032": "厂区整体搬迁引发群体性劳动争议时，可通过两级法院示范调解分类化解",
    "D2025-161-1-490-078": "出口型中小企业受冲击引发劳动争议时，可通过法院与工会联动优先调解",
    "D2025-161-1-490-130": "养老服务机构经营困难但仍对欠薪数额无争议的，可通过调解促成尽快兑付，避免一裁或一判加重困局",
    "D2025-231-1-490-002": "台湾青年在大陆从事直播带货发生劳动争议的，可通过台办等参与的多元调解妥善处理",
    "D2025-161-1-490-281": "企业因货款被拖欠、调整经营方向而与劳动者发生争议的，可通过法院与工会联合调处",
    "D2025-161-1-186-312": "医疗连锁企业大规模劳动合同纠纷还可能影响患者就医的，可依托综治中心和“总对总”机制跨部门调解",
    "D2025-161-1-186-333": "餐饮企业因股东内斗无人出面、员工又可能不当维权时，社区、仲裁、法院和劳动监察可提前介入调解",
    "D2025-161-1-186-395": "幼儿园经营亏损导致拖欠工资的，可通过法院与工会联动调解，兼顾职工生活和企业继续办学",
    "D2025-161-1-490-683": "酒店面临破产风险时的集体欠薪，可通过仲裁与法院裁调审衔接做示范调解，尽量避免破产拖空工资",
    "D2025-161-1-490-960": "外籍教师劳动争议若已衍生出系列关联纠纷，应一揽子调解，避免矛盾升级影响来华工作生活",
    "D2025-161-1-490-1050": "关联企业混同用工导致举证困难的系列劳资纠纷，可通过法院与仲裁在仲裁前联合调解",
    "D2026-161-1-490-020": "企业职工集中主张一次性养老补助而单位又经营困难的，可通过调解处理政策性待遇争议，避免连锁诉讼",
}


SLUG_KW = {
    "layoff-compensation": "severance-mediation",
    "forced-resignation": "transfer-mediation",
    "probation": "probation-mediation",
    "overtime-pay": "overtime-mediation",
    "unsigned-contract": "unsigned-contract-mediation",
    "non-compete": "noncompete-mediation",
    "workplace-bullying": "bullying-mediation",
    "other": "mediation",
}


def pipe_safe(s: str) -> str:
    return (s or "").replace("|", "／").replace("\n", " ").strip()


def short_name(title: str) -> str:
    t = re.sub(r"(调解案|仲裁案|纠纷案|化解案|案)$", "", title or "")
    return t.strip()


def first_sentence(summary: str) -> str:
    s = (summary or "").strip()
    parts = re.split(r"[。！？]", s, maxsplit=1)
    return parts[0].strip() if parts else s[:80]


def _strip_case_suffix(s: str) -> str:
    s = re.sub(r"(纠纷)?(调解案|仲裁案|化解案|案)$", "", s or "").strip("，、 ")
    return s


def scene_from_summary(summary: str, title: str, cause: str) -> str:
    s = summary or ""
    generic = {
        cause, "劳动争议", "劳动合同", "劳动合同纠纷", "劳动争议纠纷",
        "劳务合同纠纷", "劳务合同", "追索劳动报酬纠纷",
    }
    patterns = [
        r"本案(?:系一起因|系因|系一起|是因|是|系)([^。]{6,80})",
        r"该起(?:因)?([^。]{6,40})引发",
        r"该纠纷系([^，。]{6,40})",
        r"本案为([^，。]{6,40})引发",
    ]
    for pat in patterns:
        m = re.search(pat, s)
        if not m:
            continue
        sc = _strip_case_suffix(m.group(1).strip("，、 "))
        if sc and sc not in generic and "调解案" not in sc and len(sc) >= 8:
            return sc
    m = re.search(r"(?:追索劳动报酬|工伤保险|社会保险|养老保险|劳务合同|辞退纠纷)[^，。]{0,12}", title)
    if m:
        return _strip_case_suffix(m.group(0))
    return cause


def classify(r: dict) -> str:
    dno = r["case_no"]
    if dno in THEME_OVERRIDE:
        return THEME_OVERRIDE[dno]
    cause = r.get("cause") or ""
    text = (r.get("title") or "") + (r.get("summary") or "")

    # 劳务合同、社保、行政确认、建设工程、服务合同：默认 other，不硬塞进劳动合同主题
    if cause in {"劳务合同纠纷", "社会保险纠纷", "行政确认", "服务合同纠纷", "建设工程合同纠纷", "侵害商业秘密纠纷"}:
        if cause == "侵害商业秘密纠纷" and re.search(r"竞业限制", text):
            return "non-compete"
        return "other"

    if re.search(r"性骚扰|职场霸凌|欺凌", text):
        return "workplace-bullying"
    if re.search(r"试用期", text):
        return "probation"
    if re.search(r"竞业限制", text) and not re.search(r"竞业限制协议约定不规范", text):
        # 若只是事后整改建议则不归入竞业
        if "竞业限制协议约定不规范" in text and "追索劳动报酬" in (r.get("title") or ""):
            return "other"
        return "non-compete"
    # 未签书面合同 / 二倍工资，且不是只作为并列用工问题之一
    if re.search(r"二倍工资|未订立书面劳动合同", text):
        return "unsigned-contract"
    if re.search(r"加班费|包薪制|放弃加班费", text) and not re.search(r"经济补偿金和加班|经济补偿金和加班工资", text):
        return "overtime-pay"
    if re.search(r"恶意调岗|逼退|被迫解除|单方调整工作地点|停工停薪", text):
        return "forced-resignation"
    if re.search(r"跨门店调岗|搬离生产线后对劳动者调岗|对劳动者调岗引发", text):
        return "forced-resignation"
    # 工伤保险语境下的“经济补偿”不是解除补偿
    if re.search(r"工伤保险待遇|工伤保险资格|工伤事故", text) and not re.search(r"违法解除|经济性裁员|拒付经济补偿", text):
        return "other"
    if re.search(r"违法解除|经济性裁员|集体裁员|赔偿金（?2N）?|拒付经济补偿|未按约支付经济补偿|经济补偿金", text):
        return "layoff-compensation"
    if re.search(r"解除劳动合同|辞退劳动者|停止经营过程中拖欠工资", text):
        return "layoff-compensation"
    return "other"


def tags_for(r: dict, theme: str) -> list[str]:
    text = (r.get("title") or "") + (r.get("summary") or "")
    cause = r.get("cause") or ""
    tags = [cause]
    mapping = [
        (r"违法解除", "违法解除"),
        (r"经济补偿", "经济补偿"),
        (r"赔偿金", "赔偿金2N"),
        (r"经济性裁员|集体裁员|裁员", "经济补偿"),
        (r"调岗", "调岗"),
        (r"降薪", "降薪"),
        (r"被迫解除|逼退", "被迫解除"),
        (r"试用期", "试用期"),
        (r"加班", "加班费"),
        (r"未签劳动合同|未订立书面|书面劳动合同", "书面劳动合同"),
        (r"二倍工资", "二倍工资"),
        (r"竞业", "竞业限制"),
        (r"商业秘密", "商业秘密"),
        (r"性骚扰|霸凌", "职场霸凌"),
        (r"工伤", "工伤"),
        (r"社会保险|养老保险|工伤保险|欠缴社保|停缴社保|未缴纳社会保险", "社会保险"),
        (r"新就业形态|网约|平台企业|外卖|配送员", "新就业形态"),
        (r"平台", "平台用工"),
        (r"个体工商户", "个体工商户外观"),
        (r"混同用工", "混同用工"),
        (r"孕妇|产妇|孕产|女职工", "三期女职工"),
        (r"超龄", "超龄劳动者"),
    ]
    for pat, tag in mapping:
        if re.search(pat, text) and tag not in tags:
            tags.append(tag)
    if theme == "other" and "劳动权益保障" not in tags:
        # 追索劳动报酬、劳务报酬等常用补充标签
        if re.search(r"劳动报酬|欠薪|讨薪|劳务报酬|工资", text):
            tags.append("劳动权益保障")
    # 工伤“经济补偿”容易误打标签：若只是工伤保险语境，保留工伤/社会保险，去掉孤立的经济补偿？ 
    # 保留也可以，因为官方文本用了该词。但可能误导。若主题是 other 且有工伤、没有解除/裁员，去掉经济补偿标签。
    if theme == "other" and ("工伤" in tags) and not re.search(r"违法解除|经济性裁员|拒付经济补偿|解除劳动合同", text):
        tags = [t for t in tags if t != "经济补偿"]
    # 追索劳动报酬里仅整改建议提到竞业，去掉竞业标签
    if r.get("case_no") == "D2025-161-1-186-162":
        tags = [t for t in tags if t != "竞业限制"]
        if "劳动权益保障" not in tags:
            tags.append("劳动权益保障")
    # cap length, keep order
    seen = []
    for t in tags:
        if t not in seen:
            seen.append(t)
    return seen[:8]


def _is_statute_name(name: str) -> bool:
    name = (name or "").strip()
    if not name or len(name) < 2:
        return False
    # ordinary case documents, not statutes (match at end so 劳动合同法 is kept)
    if re.search(r"(通知书|指令书|提示函|统计表|协议|合同|调解书|判决书|裁定书|决定书)$", name):
        return False
    return bool(re.search(r"(法|法典|条例|规定|解释|办法|意见|通则)$", name))


def _law_name_before(before: str) -> str | None:
    s = before or ""
    for sep in ("依据", "结合", "按照", "根据", "适用", "违反", "关于", "以及", "及", "和", "与", "并", "的", "，", "。", "；", "、", "："):
        if sep in s:
            s = s.split(sep)[-1]
    s = s.strip(" 《》")
    if _is_statute_name(s):
        return s
    for i in range(len(s)):
        cand = s[i:]
        if _is_statute_name(cand) and 2 <= len(cand) <= 20:
            return cand
    return None


def extract_statutes(summary: str) -> list[str]:
    """Only keep statutes actually named in the official 要旨. Do not invent article numbers."""
    s = summary or ""
    found = []
    for m in re.finditer(
        r"《([^》]{2,40}?)》(第[一二三四五六七八九十百零〇0-9]+条(?:之[一二三四五六七八九十0-9]+)?(?:第[一二三四五六七八九十0-9]+款)?)",
        s,
    ):
        if _is_statute_name(m.group(1)):
            found.append(f"《{m.group(1)}》{m.group(2)}")
    laws_with_art = set()
    for x in found:
        mm = re.search(r"《([^》]+)》", x)
        if mm:
            laws_with_art.add(mm.group(1))
    for m in re.finditer(r"《([^》]{2,40}?)》", s):
        name = m.group(1)
        if name not in laws_with_art and _is_statute_name(name):
            found.append(f"《{name}》")
            laws_with_art.add(name)
    # bare citations such as 反不正当竞争法第9条
    for m in re.finditer(r"第([一二三四五六七八九十百0-9]+)条", s):
        name = _law_name_before(s[max(0, m.start() - 30):m.start()])
        if not name:
            continue
        full = f"《{name}》第{m.group(1)}条"
        if full not in found and not any(name in x and "第" in x for x in found):
            found.append(full)
    if "商业秘密民事司法解释" in s and "商业秘密民事司法解释" not in "".join(found):
        found.append("商业秘密民事司法解释（官方要旨未写全称）")
    out = []
    for x in found:
        if x not in out:
            out.append(x)
    return out


def make_title(r: dict, theme: str) -> str:
    dno = r["case_no"]
    if dno in CURATED_TITLES:
        return CURATED_TITLES[dno]
    title = r["title"]
    summary = r["summary"]
    sn = short_name(title)
    scene = scene_from_summary(summary, title, r["cause"])
    # distinctive mechanisms
    mech = ""
    if "示范性诉讼" in summary or "示范判决" in summary:
        mech = "可通过示范判决或示范调解带动批量化解"
    elif "总对总" in summary:
        mech = "可通过“总对总”在线诉调对接调解化解"
    elif "农民工工资优先" in summary or "直达农民工" in summary:
        mech = "应坚持工资优先兑付，并可通过多方联动促成到账"
    elif "一站式" in summary:
        mech = "可依托一站式解纷平台多方联动调解"
    elif "综治中心" in summary:
        mech = "可依托综治中心统筹各部门调解"
    else:
        mech = "可通过法院等化解单位组织的多元调解处理"

    cause = r["cause"]
    weak_scene = (
        (not scene)
        or scene in {cause, "劳动争议", "劳动合同纠纷", "劳动争议纠纷", "劳务合同纠纷"}
        or scene.endswith("调解案")
        or "调解案" in scene
        or len(scene) < 8
    )
    if cause == "劳务合同纠纷" or "劳务报酬" in title or "农民工" in title or "劳务合同" in title:
        head = "拖欠劳务报酬或农民工欠薪时，" + mech
    elif "追索劳动报酬" in title or "欠薪" in summary[:60] or "拖欠" in title:
        head = "追索劳动报酬或欠薪争议中，" + mech
    elif "工伤" in title or "工伤" in summary[:40]:
        head = "工伤保险待遇或工伤相关争议中，" + mech
    elif "社会保险" in title or "养老保险" in title:
        head = "社会保险待遇争议中，" + mech
    elif not weak_scene:
        connector = "中，" if scene.endswith("纠纷") or scene.endswith("争议") else "时，"
        head = f"{scene}{connector}{mech}"
    elif cause in {"劳动争议", "劳动合同纠纷"}:
        head = f"{cause}中，{mech}"
    else:
        head = f"{cause}中，{mech}"

    head = re.sub(r"\s+", "", head)
    head = head.replace("。。", "。")
    head = re.sub(r"时，时，", "时，", head)
    head = head.rstrip("，、 ")
    # avoid mid-word truncation; keep a complete short head
    if len(head) > 52:
        # cut at last punctuation or conjunction before 52
        cut = head[:52]
        for sep in ("，", "、", "时", "中"):
            pos = cut.rfind(sep)
            if pos >= 16:
                cut = cut[: pos + (1 if sep in "，、" else 0)]
                break
        else:
            cut = head[:52]
        head = cut.rstrip("，、的与及和")
    full = f"{head}（{sn}）"
    if len(full) > 86:
        if len(sn) > 28:
            sn = sn[:28] + "……"
        full = f"{head}（{sn}）"
    return full


def make_slug(r: dict, theme: str, used: set[str]) -> str:
    # unique, stable: dyjf + last segment of D-number + short keyword
    last = r["case_no"].split("-")[-1]
    mid = r["case_no"].split("-")[-2] if "-" in r["case_no"] else "x"
    kw = SLUG_KW.get(theme, "mediation")
    title = r["title"]
    if "工伤" in title or "工伤" in r["summary"][:30]:
        kw = "work-injury-mediation"
    elif "社会保险" in title or "养老保险" in title:
        kw = "social-insurance-mediation"
    elif "追索劳动报酬" in title or "欠薪" in title:
        kw = "wage-mediation"
    elif "劳务" in title:
        kw = "service-pay-mediation"
    elif "商业秘密" in title:
        kw = "trade-secret-mediation"
    # person token
    m = re.search(r"([\u4e00-\u9fff]{1,3}某|[0-9]+名|[0-9]+余名)", title)
    who = ""
    if m:
        # pinyin-less ascii: use numeric and cause code
        who = ""
    slug = f"dyjf-{mid}-{last}-{kw}"
    base = slug
    i = 2
    while slug in used:
        slug = f"{base}-{i}"
        i += 1
    used.add(slug)
    return slug


def make_facts(r: dict) -> str:
    scene = scene_from_summary(r["summary"], r["title"], r["cause"])
    first = first_sentence(r["summary"])
    # paraphrase, do not dump the whole 要旨
    court = r["court"]
    cause = r["cause"]
    lines = [
        f"人民法院多元解纷案例库对本案公开的是解纷要旨，未提供可核对的详细基本案情（如入职时间、工资标准、具体调解或给付金额等），本条不补写上述事实，也不用二手报道填充。",
        f"从官方要旨可见，本案针对的争议场景是：{first}。",
        f"化解单位为{court}。官方案由为{cause}。官方案件名称为“{r['title']}”。",
        "要旨同时介绍了调解过程、参与单位或化解效果，具体以官方原文为准，本条不把调解经过改写成未经官方记载的裁判结论。",
    ]
    return "".join(lines[0:1]) + "\n\n" + "".join(lines[1:])


def make_issues(r: dict) -> str:
    s = r.get("summary") or ""
    m = re.search(r"本案的争议焦点是[，,]?([^。]+。?)", s)
    if m:
        return "官方解纷要旨载明：" + "本案的争议焦点是" + m.group(1).lstrip("，,")
    # some use 争议焦点在于
    m = re.search(r"争议焦点在于([^。]+)", s)
    if m:
        return "官方解纷要旨载明，争议焦点在于" + m.group(1).rstrip("，、 ") + "。多元解纷案例库未另附独立的争议焦点栏目，本条不补充官方未载明的争点。"
    cause = r["cause"]
    return (
        f"多元解纷案例库本条未单独列明争议焦点，本条不编造争点。"
        f"官方案由为{cause}，官方案件名称为“{r['title']}”。"
        f"从解纷要旨可见，争议发生在“{scene_from_summary(s, r['title'], cause)}”这一场景。"
    )


def make_holding(r: dict) -> str:
    return "人民法院多元解纷案例库载明的解纷要旨如下：\n\n" + r["summary"].strip()


def make_tips(r: dict, theme: str) -> list[str]:
    text = r["title"] + r["summary"]
    ev = "取证：保留劳动合同、劳务协议或用工口头约定的书面痕迹，以及工资流水、考勤、工作记录、解除或调岗通知、沟通记录，和向调解组织、仲裁机构或法院提交过的材料。官方要旨未列明的入职时间、工资金额等，不要用估计数字补写。"
    pit = "避坑：这是多元解纷案例库公布的调解案例，处理结果以双方达成并履行的调解方案为准，不能直接写成“法院已经这样判决”。个案事实不同，具体请核对官方原文并咨询专业律师。"
    extras = []
    if "经济补偿" in text and theme == "layoff-compensation":
        extras.append("避坑：解除、停产、搬迁或裁员场景中，注意经济补偿是否应当支付、计算基数和年限如何确定；官方示范判决或调解里如果已经提示这些争点，要对照自己的合同和工资结构核对，而不是只看口头承诺。")
    if re.search(r"未签劳动合同|未订立书面", text):
        extras.append("避坑：未签订书面劳动合同本身就是高频风险。入职后应及时索要书面合同文本；若同时存在欠薪、欠缴社保，应把合同、工资和参保记录一并固定。")
    if "工伤" in text:
        extras.append("取证：发生工伤或职业伤害时，保留就诊记录、事故经过、劳动关系或用工证明，以及工伤认定、劳动能力鉴定或保险给付材料。单位未参保的，仍应保留能够证明用工和伤害事实的证据。")
    if "加班" in text:
        extras.append("取证：主张加班费时，尽量保留考勤、加班审批或事实上的加班记录、工资结构说明和“工资已含加班费”一类约定的原文。")
    if "竞业" in text and r["case_no"] != "D2025-161-1-186-162":
        extras.append("取证：若同时涉及竞业限制，保留竞业协议、补偿支付记录、离职交接和对方主张的竞争关系材料，避免只处理解除请求而忽略关联协议。")
    if "商业秘密" in text:
        extras.append("避坑：商业秘密争议要先弄清被主张的秘密范围是否符合法定构成要件，不要在范围不清时轻易出具承诺或和解条款；若同时有劳动仲裁，注意是否适合一揽子处理。")
    if re.search(r"农民工|劳务报酬|劳务合同", text):
        extras.append("取证：农民工或劳务报酬争议中，保留包工约定、考勤或工量记录、领工或介绍人信息、已付款凭证和项目业主、总包、分包的关系线索。官方强调工资优先兑付或垫付直达账户的，要注意钱是否真正打到自己名下。")
    if "调岗" in text:
        extras.append("取证：遇到调岗，保留原岗位约定、调岗通知、新岗位工作内容与薪酬变化、是否书面同意，以及沟通记录，便于判断是协商调整还是单方逼退。")
    if re.search(r"新就业形态|网约|平台", text):
        extras.append("取证：平台或新就业形态用工，保留App注册、派单和奖惩记录、合作或承包协议、报酬结算规则，以及实际接受谁管理、以谁的名义对外服务等材料，供判断法律关系时核对。")
    tips = [ev]
    tips.extend(extras[:2])
    tips.append(pit)
    return tips


def make_angles(r: dict, theme: str, title: str) -> list[str]:
    sn = short_name(r["title"])
    return [
        f"标题方向：《{sn}：官方调解案例里，这类争议是怎么被解开的？》",
        "结构建议：真实场景痛点 → 法律怎么判 → 普通人具体怎么取证 / 怎么写",
    ]


def make_notes(r: dict) -> str:
    return (
        f"本条据已收集的人民法院多元解纷案例库记录入库，效力层级为该库入库案例，不是人民法院案例库参考案例，也不是指导性案例。"
        f"入库编号：{r['case_no']}。官方案由：{r['cause']}。化解单位：{r['court']}。"
        f"多元解纷案例库载明的日期为入库日期 {r['date']}，官方页面未另载法院案号或单独的裁判 / 裁决日期，本条不编造案号和裁判日期。"
        f"官方页面以解纷要旨为主，未用二手媒体补写基本案情；相关法条仅在官方要旨已列明时写入，未列明的不补写条款号。"
    )


def should_include(r: dict) -> tuple[bool, str]:
    dno = r["case_no"]
    if dno in SKIP_DUP:
        kb, desc = SKIP_DUP[dno]
        return False, f"duplicate:{kb}:{desc}"
    if dno in SKIP_BORDERLINE:
        return False, "borderline-skip"
    if dno in FORCE_INCLUDE:
        return True, "force-include"
    if r.get("cause") in EXCLUDE_CAUSES:
        return False, "non-workplace"
    if r.get("cause") in INCLUDE_CAUSES:
        return True, "cause-include"
    return False, "other-cause-skip"


def load_rows() -> list[dict]:
    rows = []
    seen_url = set()
    seen_dno = set()
    with JSONL.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            # basic sanity
            if not r.get("source_url") or "dyjfalk.court.gov.cn/site/case/" not in r["source_url"]:
                raise SystemExit(f"unexpected url: {r.get('source_url')}")
            if not r.get("case_no") or not r.get("title") or not r.get("summary") or not r.get("date"):
                raise SystemExit(f"missing fields: {r.get('case_no')}")
            if r["case_no"] in seen_dno or r["source_url"] in seen_url:
                # jsonl already unique, but be safe
                continue
            seen_dno.add(r["case_no"])
            seen_url.add(r["source_url"])
            rows.append(r)
    return rows


def existing_identifiers(index: list[dict]) -> dict:
    urls = set()
    dnos = set()
    titles = set()
    case_nos = set()
    for it in index:
        if it.get("source_url"):
            urls.add(it["source_url"].strip().rstrip("/").lower())
        if it.get("case_no"):
            case_nos.add(it["case_no"].strip())
        if it.get("title"):
            titles.add(it["title"].strip())
        blob = " ".join([it.get("case_no") or "", it.get("source_url") or "", it.get("title") or ""])
        dnos.update(re.findall(r"D\d{4}-\d+-\d+-\d+-\d+", blob))
    for p in CASES_DIR.rglob("lwkb-*.md"):
        t = p.read_text(encoding="utf-8")
        dnos.update(re.findall(r"D\d{4}-\d+-\d+-\d+-\d+", t))
        for m in re.findall(r"https://dyjfalk\.court\.gov\.cn/site/case/[0-9a-fA-F-]+", t):
            urls.add(m.rstrip("/").lower())
    return {"urls": urls, "dnos": dnos, "titles": titles, "case_nos": case_nos}


def build_cases(rows: list[dict], index: list[dict]) -> tuple[list[dict], dict]:
    ids = existing_identifiers(index)
    report = {
        "source_rows": len(rows),
        "excluded_non_workplace": [],
        "skipped_borderline": [],
        "skipped_duplicates": [],
        "skipped_other": [],
        "included": 0,
    }
    selected = []
    for r in rows:
        ok, reason = should_include(r)
        if not ok:
            item = {
                "case_no": r["case_no"],
                "cause": r.get("cause"),
                "title": r.get("title"),
                "date": r.get("date"),
                "court": r.get("court"),
                "url": r.get("source_url"),
                "reason": reason,
            }
            if reason == "non-workplace":
                report["excluded_non_workplace"].append(item)
            elif reason == "borderline-skip":
                cause, title, why = SKIP_BORDERLINE[r["case_no"]]
                item["reason_detail"] = why
                report["skipped_borderline"].append(item)
            elif reason.startswith("duplicate:"):
                kb, desc = SKIP_DUP[r["case_no"]]
                item["matched"] = kb
                item["matched_desc"] = desc
                report["skipped_duplicates"].append(item)
            else:
                report["skipped_other"].append(item)
            continue
        # identifier dedup against existing KB
        url = r["source_url"].strip().rstrip("/").lower()
        if url in ids["urls"] or r["case_no"] in ids["dnos"] or r["title"].strip() in ids["titles"]:
            report["skipped_duplicates"].append({
                "case_no": r["case_no"],
                "title": r["title"],
                "reason": "identifier-overlap-with-existing-kb",
                "url": r["source_url"],
            })
            continue
        selected.append(r)

    selected.sort(key=lambda x: (x["date"], x["case_no"], x["source_url"]))
    used_slugs: set[str] = set()
    used_titles: set[str] = set()
    cases = []
    for i, r in enumerate(selected):
        n = START_N + i
        cid = f"lwkb-{n:03d}"
        theme = classify(r)
        title = make_title(r, theme)
        if title in used_titles:
            title = f"{title}（入库编号{r['case_no']}）"
        used_titles.add(title)
        slug = make_slug(r, theme, used_slugs)
        statutes = extract_statutes(r["summary"])
        case_no_field = f"官方发布时未公布法院案号（多元解纷案例库仅载明入库编号 {r['case_no']}）"
        pub_date = r["date"]
        cases.append({
            "id": cid,
            "slug": slug,
            "theme": theme,
            "title": title,
            "parties": r["title"],
            "tags": tags_for(r, theme),
            "case_no": case_no_field,
            "d_no": r["case_no"],
            "cause": r["cause"],
            "court": r["court"],
            "decision_date": f"官方发布时未公布具体裁判 / 裁决日期（多元解纷案例库载明的日期为入库日期 {pub_date}）",
            "pub_date": f"{pub_date}（多元解纷案例库入库日期）",
            "pub_date_raw": pub_date,
            "source_type": SOURCE_TYPE,
            "source_name": f"{r['title']}｜人民法院多元解纷案例库（入库编号 {r['case_no']}）",
            "source_url": r["source_url"],
            "statutes": statutes,
            "facts": make_facts(r),
            "issues": make_issues(r),
            "holding": make_holding(r),
            "tips": make_tips(r, theme),
            "angles": make_angles(r, theme, title),
            "notes": make_notes(r),
        })
    report["included"] = len(cases)
    return cases, report


def render_case(c: dict) -> str:
    statutes = c.get("statutes") or []
    statute_line = "；".join(statutes) if statutes else "官方解纷要旨未列明具体条款"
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
        f"| 标签 | {pipe_safe(tags)} |",
        f"| 案件名称 | {pipe_safe(c.get('parties') or c['title'])} |",
        f"| 审理法院 / 处理机构 | {pipe_safe(court)} |",
        f"| 案号 | {pipe_safe(case_no)} |",
        f"| 裁判 / 裁决日期 | {pipe_safe(date_line)} |",
        f"| 官方发布日期 | {pipe_safe(c.get('pub_date') or '见信源页面')} |",
        f"| 案例效力层级 | {pipe_safe(c.get('source_type') or '')} |",
        f"| 官方信源 | [{pipe_safe(c.get('source_name'))}]({c.get('source_url')}) |",
        f"| 相关法条 | {pipe_safe(statute_line)} |",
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
        "\n".join(f"- {x}" for x in tips) if tips else "- （暂无）",
        "",
        "## 可做公众号选题的角度",
        "",
        "\n".join(f"- {x}" for x in angles) if angles else "- （暂无）",
        "",
        "## 收录说明",
        "",
        "- 收录依据：已核验上述官方页面（本批依据已收集的多元解纷案例库 JSONL 所载入库编号、化解单位、入库日期、案由、解纷要旨与库内链接），根据官方公布的解纷要旨改写提示语，未粘贴调解书或裁判文书全文，未编造案情数字或法院案号。",
        f"- 核验日期：{VERIFY_DATE}。",
        "",
        c["notes"].strip(),
        "",
    ]
    return "\n".join(lines)


def rewrite_index_md(existing_index: list[dict]) -> None:
    lines = [
        "# 案例总目录",
        "",
        f"本库共收录 **{len(existing_index)}** 条已核验官方出处的案例。分类计数见 README。条目按主题排列，同一主题内按官方发布日期、再按编号排列。",
        "",
        "> 这是普法科普与内容生产用知识库，不是法律意见；覆盖并非全部五年案例。",
        "",
    ]
    by_theme: dict[str, list] = defaultdict(list)
    for it in existing_index:
        by_theme[it["theme"]].append(it)
    for theme, cn in THEME_CN.items():
        items = list(by_theme.get(theme, []))

        def sort_key(it):
            d = it.get("date") or ""
            # strip suffix like （多元解纷案例库入库日期）
            d0 = d.split("（")[0]
            return (d0, it["id"])

        items.sort(key=sort_key)
        lines.append(f"## {cn}（{len(items)}）")
        lines.append("")
        if not items:
            lines.append("（本批暂无，待后续按 CONTRIBUTING.md 补充。）")
            lines.append("")
            continue
        for it in items:
            rel = it["path"].replace("cases/", "")
            lines.append(
                f"- [{it['id']}]({rel}) {it['title']}"
                f"（{it['date']}；{it['case_no']}）"
            )
        lines.append("")
    (CASES_DIR / "_index.md").write_text("\n".join(lines), encoding="utf-8")


def patch_readme(new_count: int, new_start: str, new_end: str, total: int, theme_cnt: Counter) -> None:
    p = ROOT / "README.md"
    text = p.read_text(encoding="utf-8")
    remain = 1000 - total
    # insert seventh batch line after sixth batch
    old = (
        "- 第六批扩收核验日期：2026-12-03（美国东部时间，同日继续完成），据已打开的官方全文新增 **52** 条（lwkb-332 至 lwkb-383）\n"
        "- 当前合计：**383** 条（未编造、未拆条、未用二手自媒体填数）\n"
        " - 距 1000 条目标仍差 **617** 条。本轮只收录实际打开并能核对全文的官方案例，并未达到 1000 条。\n"
    )
    # handle exact text from file
    old = (
        "- 第六批扩收核验日期：2026-12-03（美国东部时间，同日继续完成），据已打开的官方全文新增 **52** 条（lwkb-332 至 lwkb-383）\n"
        "- 当前合计：**383** 条（未编造、未拆条、未用二手自媒体填数）\n"
        "- 距 1000 条目标仍差 **617** 条。本轮只收录实际打开并能核对全文的官方案例，并未达到 1000 条。\n"
    )
    new = (
        "- 第六批扩收核验日期：2026-12-03（美国东部时间，同日继续完成），据已打开的官方全文新增 **52** 条（lwkb-332 至 lwkb-383）\n"
        f"- 第七批扩收核验日期：2026-12-03（美国东部时间，同日继续完成），据已收集的多元解纷案例库劳动及相关 JSONL 新增 **{new_count}** 条（{new_start} 至 {new_end}）\n"
        f"- 当前合计：**{total}** 条（未编造、未拆条、未用二手自媒体填数）\n"
        f"- 距 1000 条目标仍差 **{remain}** 条。本轮只收录能核对官方出处的案例，并未达到 1000 条。\n"
    )
    if old not in text:
        raise SystemExit("README header block not found")
    text = text.replace(old, new, 1)

    # category table
    old_table = (
        "| 主题目录 | 条数 | 说明 |\n"
        "| --- | --- | --- |\n"
        "| `cases/layoff-compensation/` | 107 | 违法解除与 2N、经济补偿基数、工龄连续计算、N 与 2N 不得同时获得、连续二次固定期限后的无固定期限选择权、延迟退休下的违法终止等 |\n"
        "| `cases/forced-resignation/` | 19 | 调岗降薪、单方调整工作地点、逼写辞职后不合理调岗并停工停薪等 |\n"
        "| `cases/probation/` | 4 | 试用期解除、口头辞退、录用条件；本轮仍未补到新的官方试用期专集 |\n"
        "| `cases/overtime-pay/` | 21 | 加班费、包薪制、线上加班、提成不能替代法定节假日加班费等 |\n"
        "| `cases/unsigned-contract/` | 39 | 未签 / 不续签书面合同的二倍工资、未交付文本与二倍工资的区分、高管过错、仲裁时效等 |\n"
        "| `cases/non-compete/` | 33 | 主体适格、竞争关系判断、违约后返还补偿并支付违约金等 |\n"
        "| `cases/workplace-bullying/` | 9 | 职场性骚扰、骚扰女同事被合法解除等；该主题仍偏少 |\n"
        "| `cases/other/` | 151 | 新就业形态与劳动关系认定、工伤、社保、超龄用工、治理欠薪、挂靠工伤保险责任等 |\n"
        "| **合计** | **383** | 第一批 86 条，第二批 118 条，第三批 50 条，第四批 38 条，第五批 39 条，第六批 52 条 |\n"
    )
    new_table = (
        "| 主题目录 | 条数 | 说明 |\n"
        "| --- | --- | --- |\n"
        f"| `cases/layoff-compensation/` | {theme_cnt['layoff-compensation']} | 违法解除与 2N、经济补偿基数、工龄连续计算、N 与 2N 不得同时获得、连续二次固定期限后的无固定期限选择权、延迟退休下的违法终止，以及本批多元解纷库中的裁员、解除和经济补偿调解案例等 |\n"
        f"| `cases/forced-resignation/` | {theme_cnt['forced-resignation']} | 调岗降薪、单方调整工作地点、逼写辞职后不合理调岗并停工停薪，以及本批生产线搬离后调岗等调解案例 |\n"
        f"| `cases/probation/` | {theme_cnt['probation']} | 试用期解除、口头辞退、录用条件；本轮多元解纷库未补到新的试用期专集，该主题仍偏少 |\n"
        f"| `cases/overtime-pay/` | {theme_cnt['overtime-pay']} | 加班费、包薪制、线上加班、提成不能替代法定节假日加班费等 |\n"
        f"| `cases/unsigned-contract/` | {theme_cnt['unsigned-contract']} | 未签 / 不续签书面合同的二倍工资、未交付文本与二倍工资的区分、高管过错、仲裁时效等 |\n"
        f"| `cases/non-compete/` | {theme_cnt['non-compete']} | 主体适格、竞争关系判断、违约后返还补偿并支付违约金等 |\n"
        f"| `cases/workplace-bullying/` | {theme_cnt['workplace-bullying']} | 职场性骚扰、骚扰女同事被合法解除等；该主题仍偏少 |\n"
        f"| `cases/other/` | {theme_cnt['other']} | 新就业形态与劳动关系认定、工伤、社保、超龄用工、治理欠薪、挂靠工伤保险责任，以及本批大量劳务合同纠纷、追索劳动报酬等调解案例 |\n"
        f"| **合计** | **{total}** | 第一批 86 条，第二批 118 条，第三批 50 条，第四批 38 条，第五批 39 条，第六批 52 条，第七批 {new_count} 条 |\n"
    )
    if old_table not in text:
        raise SystemExit("README category table not found")
    text = text.replace(old_table, new_table, 1)

    # add source row for dyjfalk
    old_row = (
        "| 多元解纷案例库首页可打开但内容为脚本加载，无浏览器无法检索，记为缺口。中国裁判文书网仍不宜作为逐案核验来源。 |"
    )
    # That's in section 8. Also update the table in section 5.
    needle = "| 中国裁判文书网 wenshu.court.gov.cn | **近年公开查阅普遍受限**，本批未作为逐案核验来源 |"
    insert = (
        "| 人民法院多元解纷案例库 dyjfalk.court.gov.cn | **第七批已据已收集的劳动及相关 JSONL 入库**。"
        f"源文件 `tools/data/duoyuan-jieffen-labor.jsonl` 共 368 条官方记录（入库日期 2024-12-26 至 2026-11-24），"
        f"去重及职场相关性筛选后新增 {new_count} 条，官方信源均为库内 `https://dyjfalk.court.gov.cn/site/case/{{uuid}}` 链接。"
        "劳动争议、劳动合同、劳务合同、社会保险等案由已按已收集记录入完，仍不是该库全部纠纷类型，也仍未达到 1000 条。 |\n"
        "| 中国裁判文书网 wenshu.court.gov.cn | **近年公开查阅普遍受限**，本批未作为逐案核验来源 |"
    )
    if needle not in text:
        raise SystemExit("README source table wenshu row not found")
    text = text.replace(needle, insert, 1)

    old_gap = (
        "六批合计已覆盖最高法、广东、北京、贵州、云南（含 2026 年 12 则）、天津、江苏（含 2025 年裁审衔接 6 则）、上海、川渝、湖南（含 2025 年 5 则）、河南、福建、宁夏、吉林、山东 2025 十大、西藏第一批、陕西第一批及部分中院 / 区法院 / 检察机关官方专集，并收入人民法院案例库入库参考案例和最高法治理欠薪典型案例（补全此前未收的 4 则），总量 383 条，距 1000 条还差 617 条。**不以虚构案例填数，也不声称已经收全或达到 1000 条。**"
    )
    new_gap = (
        f"七批合计已覆盖最高法、广东、北京、贵州、云南（含 2026 年 12 则）、天津、江苏（含 2025 年裁审衔接 6 则）、上海、川渝、湖南（含 2025 年 5 则）、河南、福建、宁夏、吉林、山东 2025 十大、西藏第一批、陕西第一批及部分中院 / 区法院 / 检察机关官方专集，并收入人民法院案例库入库参考案例、最高法治理欠薪典型案例（补全此前未收的 4 则），以及人民法院多元解纷案例库本批新增的 {new_count} 则劳动及相关调解案例，总量 {total} 条，距 1000 条还差 {remain} 条。**不以虚构案例填数，也不声称已经收全或达到 1000 条。**"
    )
    if old_gap not in text:
        raise SystemExit("README gap paragraph not found")
    text = text.replace(old_gap, new_gap, 1)

    old_item4 = "4. 多元解纷案例库首页可打开但内容为脚本加载，无浏览器无法检索，记为缺口。中国裁判文书网仍不宜作为逐案核验来源。"
    new_item4 = (
        "4. 多元解纷案例库已据本批收集的劳动及相关 JSONL 去重入库；该库其他非劳动案由和未进入本批源文件的篇目仍可继续按职场相关性补收。"
        "中国裁判文书网仍不宜作为逐案核验来源。"
    )
    if old_item4 not in text:
        raise SystemExit("README item4 not found")
    text = text.replace(old_item4, new_item4, 1)

    old_item5 = "5. 主题上试用期仍只有 4 条，本轮未找到新的官方试用期专集；职场霸凌仍为 9 条；加班费基数专集仍不足。"
    new_item5 = (
        f"5. 主题上试用期仍只有 {theme_cnt['probation']} 条，本轮多元解纷库未补到新的试用期专集；"
        f"职场霸凌仍为 {theme_cnt['workplace-bullying']} 条；加班费基数专集仍不足。"
    )
    if old_item5 not in text:
        raise SystemExit("README item5 not found")
    text = text.replace(old_item5, new_item5, 1)

    p.write_text(text, encoding="utf-8")


def patch_sources(new_count: int, new_start: str, new_end: str, total: int, report: dict) -> None:
    p = ROOT / "sources.md"
    text = p.read_text(encoding="utf-8")
    remain = 1000 - total
    old_intro = (
        "第一批 86 条，第二批新增 118 条，第三批新增 50 条，第四批新增 38 条，第五批新增 39 条，第六批新增 52 条，合计 383 条。"
    )
    new_intro = (
        f"第一批 86 条，第二批新增 118 条，第三批新增 50 条，第四批新增 38 条，第五批新增 39 条，第六批新增 52 条，第七批新增 {new_count} 条，合计 {total} 条。"
    )
    if old_intro not in text:
        raise SystemExit("sources intro not found")
    text = text.replace(old_intro, new_intro, 1)

    # update priority table cell about dyjf if present; add 2.9 section before section 3
    dup_lines = []
    for it in report["skipped_duplicates"]:
        dup_lines.append(
            f"  - {it['case_no']}《{it['title']}》与已收录的 {it.get('matched')}（{it.get('matched_desc')}）为同一纠纷在多元解纷案例库中的再收录，未重复写入。"
        )
    border_lines = []
    for it in report["skipped_borderline"]:
        border_lines.append(
            f"  - {it['case_no']}《{it['title']}》（{it['cause']}）：{it.get('reason_detail')}"
        )
    nw = report["excluded_non_workplace"]
    nw_causes = Counter(x["cause"] for x in nw)
    nw_cause_txt = "、".join(f"{k} {v} 条" for k, v in sorted(nw_causes.items(), key=lambda kv: (-kv[1], kv[0])))

    section = f"""

## 2.9 第七批（2026-12-03）人民法院多元解纷案例库

- 源文件为已收集的 `tools/data/duoyuan-jieffen-labor.jsonl`（{report['source_rows']} 条，库内链接均为 `https://dyjfalk.court.gov.cn/site/case/{{uuid}}`，官方日期 2024-12-26 至 2026-11-24）。本批未再重新爬取。JSONL 中的 `case_no` 是该库入库编号（D 字编号），不是法院案号；源文件通常未载法院案号，条目中如实注明，未编造案号。
- 去重及职场相关性筛选后新增 {new_count} 条写入正库（{new_start} 至 {new_end}），源文件的结构化结果见 `tools/data/33-duoyuan-jieffen.json`。效力层级写为“人民法院多元解纷案例库入库案例”，不与人民法院案例库参考案例混用。公开内容以解纷要旨为主，争议焦点、裁判要旨栏目和法条仅在官方要旨已载明时写入。
- 跳过已在本库出现的同一纠纷 {len(report['skipped_duplicates'])} 条（人社部与最高人民法院联合典型案例在该库中的再收录）：
{chr(10).join(dup_lines) if dup_lines else "  - （无）"}
- 因并非职场或劳动争议未收 {len(nw)} 条（经济补偿等关键词带入的非劳动案由：{nw_cause_txt}）。
- 临界案由审后决定：
{chr(10).join(border_lines) if border_lines else "  - （无）"}
  - 已收入的临界案：服务合同纠纷 D2026-161-1-137-1201（标题和要旨含员工及劳务报酬）；建设工程合同纠纷 D2026-161-1-115-470（要旨明确为农民工讨薪并垫付工资直达账户）。
- 本批条目的官方信源均为多元解纷案例库 `site/case/{{uuid}}` 链接。劳动争议、劳动合同纠纷、劳务合同纠纷、社会保险纠纷等已收集案由已按本批源文件入完，不表示该库已穷尽全部职场案例，也仍未达到 1000 条。

"""
    anchor = "## 3. 后续补充方法（建议的下一批）"
    if anchor not in text:
        raise SystemExit("sources section 3 not found")
    text = text.replace(anchor, section + anchor, 1)

    # update next-step item about opening dyjfalk
    old_n3 = "用浏览器打开多元解纷案例库；并继续在最高法官网和已登录的人民法院案例库中检索尚未收录的参考案例。"
    new_n3 = (
        "多元解纷案例库劳动及相关已收集记录已在第七批入库，若继续补收应避开本批已写入的入库编号，并仍只收职场或劳动相关篇目；"
        "同时继续在最高法官网和已登录的人民法院案例库中检索尚未收录的参考案例。"
    )
    if old_n3 not in text:
        raise SystemExit("sources next-step item 3 fragment not found")
    text = text.replace(old_n3, new_n3, 1)

    # soften earlier "无法检索全文" leftover in 2.8 so it does not contradict this batch
    old_28 = "多元解纷案例库 https://dyjfalk.court.gov.cn/ 仍为脚本加载页，无浏览器无法检索全文。中国裁判文书网仍不宜作为逐案核验来源。人民法院案例库本轮未再扫描第五批已收集的同一批劳动争议记录。"
    new_28 = (
        "多元解纷案例库 https://dyjfalk.court.gov.cn/ 在第六批时仍记为脚本加载、未能按页检索全文；第七批已据随后收集的劳动及相关 JSONL 入库，见下文 2.9。"
        "中国裁判文书网仍不宜作为逐案核验来源。人民法院案例库第六批未再扫描第五批已收集的同一批劳动争议记录。"
    )
    if old_28 in text:
        text = text.replace(old_28, new_28, 1)

    p.write_text(text, encoding="utf-8")


def verify(expected_total: int, new_cases: list[dict]) -> list[str]:
    problems = []
    files = list(CASES_DIR.rglob("lwkb-*.md"))
    if len(files) != expected_total:
        problems.append(f"lwkb-*.md count {len(files)} != expected {expected_total}")
    index = json.loads((ROOT / "index.json").read_text(encoding="utf-8"))
    if len(index) != expected_total:
        problems.append(f"index.json length {len(index)} != expected {expected_total}")
    if len(files) != len(index):
        problems.append(f"lwkb-*.md count {len(files)} != index.json {len(index)}")
    ids = [it["id"] for it in index]
    if len(ids) != len(set(ids)):
        problems.append("duplicate ids in index.json")
    nums = []
    for i in ids:
        m = re.fullmatch(r"lwkb-(\d+)", i)
        if not m:
            problems.append(f"bad id {i}")
        else:
            nums.append(int(m.group(1)))
    if nums:
        if min(nums) != 1 or max(nums) != expected_total:
            problems.append(f"id range {min(nums)}-{max(nums)} expected 1-{expected_total}")
        missing = [n for n in range(1, expected_total + 1) if n not in set(nums)]
        if missing:
            problems.append(f"missing ids: {missing[:10]}... ({len(missing)})" if len(missing) > 10 else f"missing ids: {missing}")
    # new entries
    by_id = {it["id"]: it for it in index}
    for c in new_cases:
        it = by_id.get(c["id"])
        if not it:
            problems.append(f"new id missing in index: {c['id']}")
            continue
        if "dyjfalk.court.gov.cn/site/case/" not in (it.get("source_url") or ""):
            problems.append(f"{c['id']} missing dyjfalk source_url in index")
        path = ROOT / it["path"]
        if not path.exists():
            problems.append(f"missing file {it['path']}")
            continue
        body = path.read_text(encoding="utf-8")
        if c["source_url"] not in body:
            problems.append(f"{c['id']} file missing source_url")
        if c["d_no"] not in body:
            problems.append(f"{c['id']} file missing D-number")
        if "人民法院多元解纷案例库" not in body:
            problems.append(f"{c['id']} file missing source label")
    # excluded should not appear
    for dno in list(SKIP_BORDERLINE) + list(SKIP_DUP) :
        for p in files:
            t = p.read_text(encoding="utf-8")
            if dno in t and re.search(r"lwkb-(\d+)", p.name):
                n = int(re.search(r"lwkb-(\d+)", p.name).group(1))
                if n >= START_N:
                    problems.append(f"excluded/dup {dno} found in new file {p.name}")
    return problems


def main() -> None:
    dry = "--dry-run" in sys.argv
    rows = load_rows()
    index = json.loads((ROOT / "index.json").read_text(encoding="utf-8"))
    if len(index) != START_N - 1:
        raise SystemExit(f"expected existing index length {START_N-1}, got {len(index)}")
    existing_ids = {x["id"] for x in index}
    existing_paths = {x["path"] for x in index}

    cases, report = build_cases(rows, index)
    print(f"source rows: {report['source_rows']}")
    print(f"excluded non-workplace: {len(report['excluded_non_workplace'])}")
    print(f"skipped borderline: {len(report['skipped_borderline'])}")
    print(f"skipped duplicates: {len(report['skipped_duplicates'])}")
    print(f"skipped other: {len(report['skipped_other'])}")
    print(f"included: {report['included']}")
    cnt = Counter(c["theme"] for c in cases)
    print("new theme counts:")
    for k in THEME_CN:
        print(f"  {k}: {cnt[k]}")

    if dry:
        # uniqueness checks
        titles = [c["title"] for c in cases]
        if len(titles) != len(set(titles)):
            dups = [t for t in titles if titles.count(t) > 1]
            print("TITLE COLLISIONS", set(dups))
        print("sample titles:")
        for c in cases[:8] + cases[-3:]:
            print(f"  {c['id']} [{c['theme']}] {c['title']}")
        OUT_JSON.write_text(json.dumps(cases, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"wrote dry-run json {OUT_JSON} ({len(cases)})")
        return

    # write files
    for c in cases:
        if c["id"] in existing_ids:
            raise SystemExit(f"id already exists: {c['id']}")
        rel = f"cases/{c['theme']}/{c['id']}-{c['slug']}.md"
        if rel in existing_paths:
            raise SystemExit(f"path already exists: {rel}")
        path = ROOT / rel
        if path.exists():
            raise SystemExit(f"file already exists, refusing to overwrite: {path}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render_case(c), encoding="utf-8")
        index.append({
            "id": c["id"],
            "title": c["title"],
            "tags": c.get("tags") or [],
            "case_no": c.get("case_no") or "官方发布时未公布案号",
            "date": c.get("pub_date") or "",
            "court": c.get("court") or "",
            "path": rel,
            "source_url": c.get("source_url") or "",
            "theme": c["theme"],
            "source_type": c.get("source_type") or "",
        })
        existing_ids.add(c["id"])
        existing_paths.add(rel)

    (ROOT / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    rewrite_index_md(index)
    OUT_JSON.write_text(json.dumps(cases, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    total = len(index)
    theme_all = Counter(it["theme"] for it in index)
    new_start, new_end = cases[0]["id"], cases[-1]["id"]
    patch_readme(len(cases), new_start, new_end, total, theme_all)
    patch_sources(len(cases), new_start, new_end, total, report)

    problems = verify(total, cases)
    print(f"Index now {total} cases")
    for k in THEME_CN:
        print(f"  {k}: {theme_all[k]}")
    if problems:
        print("VERIFY FAIL:")
        for x in problems:
            print(" -", x)
        raise SystemExit(1)
    print("VERIFY OK")
    # write a machine report for the parent
    report_out = {
        "new_cases": len(cases),
        "id_range": [new_start, new_end],
        "new_total": total,
        "distance_to_1000": 1000 - total,
        "skipped_duplicates": report["skipped_duplicates"],
        "excluded_non_workplace_count": len(report["excluded_non_workplace"]),
        "excluded_non_workplace": report["excluded_non_workplace"],
        "skipped_borderline": report["skipped_borderline"],
        "skipped_other": report["skipped_other"],
        "new_theme_counts": dict(cnt),
        "all_theme_counts": dict(theme_all),
        "verify": "OK",
    }
    Path("/tmp/duoyuan-ingest-report.json").write_text(
        json.dumps(report_out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("wrote /tmp/duoyuan-ingest-report.json")


if __name__ == "__main__":
    main()
