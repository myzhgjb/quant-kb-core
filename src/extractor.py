"""实体抽取：规则 + 词典抽取公司、行业、指标、数值、时间。

借鉴 QuantMind 研报知识抽取思路，用可解释的词典/正则替代黑盒模型：
- 公司与行业用「公司名 -> 行业」词典互相增强
- 指标用别名表归一（营收 -> 营业收入）
- 数值用正则带单位识别，时间归一到 2025Q3 / 2025FY 形式
"""

from __future__ import annotations

import re
from typing import Iterable

from .models import Entity

# 公司 -> 所属行业（同时作为公司词典与行业词典）
COMPANY_INDUSTRY: dict[str, str] = {
    "贵州茅台": "食品饮料",
    "宁德时代": "电力设备",
    "比亚迪": "汽车",
    "招商银行": "银行",
    "中芯国际": "半导体",
    "隆基绿能": "光伏",
}

# 行业补充词（不在公司映射里出现但研报中常见的板块词）
EXTRA_INDUSTRIES: tuple[str, ...] = ("白酒", "新能源汽车", "储能", "动力电池", "银行业")

# 指标别名 -> 规范指标名
METRIC_ALIASES: dict[str, str] = {
    "营业收入": "营业收入",
    "营收": "营业收入",
    "营业总收入": "营业收入",
    "归母净利润": "归母净利润",
    "净利润": "净利润",
    "毛利率": "毛利率",
    "净利率": "净利率",
    "净资产收益率": "ROE",
    "ROE": "ROE",
    "每股收益": "EPS",
    "EPS": "EPS",
    "装机量": "装机量",
    "销量": "销量",
    "市占率": "市占率",
    "研发费用": "研发费用",
}

NUMBER_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(亿元|万元|%|％|亿|万|GWh|GW|TWh|万台|万吨)?")
TIME_RE = re.compile(
    r"(20\d{2})\s*年(?:\s*(前三季度|第一季度|第二季度|第三季度|第四季度|"
    r"一季度|二季度|三季度|四季度|全年|上半年|下半年|Q[1-4]))?"
)
QUARTER_MAP: dict[str, str] = {
    "第一季度": "Q1", "一季度": "Q1", "Q1": "Q1",
    "第二季度": "Q2", "二季度": "Q2", "Q2": "Q2",
    "第三季度": "Q3", "三季度": "Q3", "Q3": "Q3", "前三季度": "Q3",
    "第四季度": "Q4", "四季度": "Q4", "Q4": "Q4",
    "全年": "FY", "上半年": "H1", "下半年": "H2",
}
CLAUSE_SPLIT_RE = re.compile(r"[，,；;。！!？?\n]")


def normalize_time(year: str, suffix: str | None) -> str:
    """2025 + 三季度 -> 2025Q3；无后缀则保留年份。"""
    if not suffix:
        return year
    return year + QUARTER_MAP.get(suffix, "")


def normalize_unit(unit: str | None) -> str:
    """统一百分号与金额单位。"""
    if not unit:
        return ""
    return {"％": "%", "亿": "亿元", "万": "万元"}.get(unit, unit)


class EntityExtractor:
    """词典 + 正则的轻量实体抽取器。"""

    def extract(self, text: str) -> list[Entity]:
        found: list[Entity] = []
        for name, industry in COMPANY_INDUSTRY.items():
            idx = text.find(name)
            if idx >= 0:
                found.append(Entity("company", name, name, idx, idx + len(name)))
                found.append(Entity("industry", industry, industry, idx, idx + len(name)))
        for word in EXTRA_INDUSTRIES:
            idx = text.find(word)
            if idx >= 0:
                found.append(Entity("industry", word, word, idx, idx + len(word)))
        # 长别名优先，避免「营收」抢在「营业收入」前面；同时跳过被长别名包含的短别名
        metric_spans: list[tuple[int, int]] = []
        for alias in sorted(METRIC_ALIASES, key=len, reverse=True):
            idx = text.find(alias)
            if idx < 0:
                continue
            span = (idx, idx + len(alias))
            if any(idx < end and span[1] > start for start, end in metric_spans):
                continue
            metric_spans.append(span)
            found.append(Entity("metric", alias, METRIC_ALIASES[alias], *span))
        for match in NUMBER_RE.finditer(text):
            found.append(
                Entity("number", match.group(1), normalize_unit(match.group(2)),
                       match.start(), match.end())
            )
        for match in TIME_RE.finditer(text):
            normalized = normalize_time(match.group(1), match.group(2))
            found.append(Entity("time", match.group(0).strip(), normalized,
                                match.start(), match.end()))
        # 同一位置同类实体只保留一个；不同数值/不同位置的实体都保留
        seen: set[tuple[str, str, int]] = set()
        unique: list[Entity] = []
        for entity in sorted(found, key=lambda e: (e.start, e.kind)):
            key = (entity.kind, entity.normalized, entity.start)
            if key not in seen:
                seen.add(key)
                unique.append(entity)
        return unique

    def clauses(self, text: str) -> list[str]:
        """按中文标点切成小句，便于把指标与最近的数值配对。"""
        return [c.strip() for c in CLAUSE_SPLIT_RE.split(text) if c.strip()]

    def kinds(self, entities: Iterable[Entity], kind: str) -> list[Entity]:
        return [e for e in entities if e.kind == kind]
