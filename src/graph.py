"""内存知识图谱：节点 + 边 + 事实索引，支持按实体或条件查询。

一条 Fact 展开成 4 个节点（公司/指标/数值/时间）与 3 条边，
因此既能做「某公司的所有事实」，也能做「某指标的所有事实」。
"""

from __future__ import annotations

from collections import Counter
from typing import Iterable

from .models import Fact


class KnowledgeGraph:
    """轻量图结构，纯 dict/list 实现。"""

    def __init__(self) -> None:
        self.nodes: dict[str, dict] = {}
        self.edges: list[tuple[str, str, str]] = []
        self.facts: list[Fact] = []

    @staticmethod
    def node_id(kind: str, value: str) -> str:
        return f"{kind}:{value}"

    def add_fact(self, fact: Fact) -> None:
        company = self.node_id("company", fact.company)
        metric = self.node_id("metric", fact.metric)
        value = self.node_id("value", f"{fact.value}{fact.unit}")
        period = self.node_id("time", fact.period)
        for node_id, kind, label in (
            (company, "company", fact.company),
            (metric, "metric", fact.metric),
            (value, "value", f"{fact.value}{fact.unit}"),
            (period, "time", fact.period),
        ):
            self.nodes.setdefault(node_id, {"id": node_id, "kind": kind, "label": label})
        for source, target, rel in (
            (company, metric, "指标"), (metric, value, "数值"), (value, period, "时间")
        ):
            edge = (source, target, rel)
            if edge not in self.edges:
                self.edges.append(edge)
        self.facts.append(fact)

    def add_facts(self, facts: Iterable[Fact]) -> int:
        before = len(self.facts)
        for fact in facts:
            self.add_fact(fact)
        return len(self.facts) - before

    def query(
        self,
        company: str | None = None,
        metric: str | None = None,
        period: str | None = None,
    ) -> list[Fact]:
        """多条件过滤；period 传 4 位年份时按前缀匹配（如 2025 命中 2025Q3）。"""
        result = []
        for fact in self.facts:
            if company and fact.company != company:
                continue
            if metric and fact.metric != metric:
                continue
            if period and not (fact.period == period or fact.period.startswith(period)):
                continue
            result.append(fact)
        return result

    def query_by_entity(self, value: str, kind: str | None = None) -> list[Fact]:
        """按任意实体值反查相关事实；kind 为空时模糊匹配四个字段。"""
        result = []
        for fact in self.facts:
            if kind == "company":
                hit = fact.company == value
            elif kind == "metric":
                hit = fact.metric == value
            elif kind == "time":
                hit = fact.period.startswith(value)
            elif kind == "value":
                hit = f"{fact.value}{fact.unit}" == value
            else:
                hit = any(
                    value in field
                    for field in (fact.company, fact.metric, fact.period,
                                  f"{fact.value}{fact.unit}")
                )
            if hit:
                result.append(fact)
        return result

    def neighbors(self, node_id: str) -> list[str]:
        """返回与某节点直接相连的节点 ID 及关系。"""
        result: list[str] = []
        for source, target, rel in self.edges:
            if source == node_id:
                result.append(f"--{rel}--> {target}")
            elif target == node_id:
                result.append(f"<--{rel}-- {source}")
        return result

    def stats(self) -> dict:
        kinds = Counter(node["kind"] for node in self.nodes.values())
        return {
            "nodes": len(self.nodes),
            "edges": len(self.edges),
            "facts": len(self.facts),
            "by_kind": dict(kinds),
        }
