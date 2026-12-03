"""自然语言事实查询：把「贵州茅台2025年营收」转成图查询条件。

复用 EntityExtractor 的词典做实体识别，再交给 KnowledgeGraph.query，
返回带原文的 QueryAnswer，便于 CLI 或上层应用直接展示。
"""

from __future__ import annotations

from dataclasses import dataclass

from .extractor import EntityExtractor
from .graph import KnowledgeGraph
from .models import Fact


@dataclass
class QueryAnswer:
    """一次查询的回答。"""

    question: str
    conditions: dict[str, str]
    facts: list[Fact]
    message: str


class QueryEngine:
    """自然语言 -> 结构化查询条件 -> 事实列表。"""

    def __init__(self, extractor: EntityExtractor | None = None) -> None:
        self.extractor = extractor or EntityExtractor()

    def parse(self, question: str) -> dict[str, str]:
        """抽取公司、指标、时间；「同比」修饰词自动拼到指标名后。"""
        entities = self.extractor.extract(question)
        companies = self.extractor.kinds(entities, "company")
        metrics = self.extractor.kinds(entities, "metric")
        times = self.extractor.kinds(entities, "time")
        conditions: dict[str, str] = {}
        if companies:
            conditions["company"] = companies[0].normalized
        if metrics:
            name = metrics[0].normalized
            if "同比" in question and "增长" in question:
                name += "同比增速"
            conditions["metric"] = name
        if times:
            conditions["period"] = times[0].normalized
        return conditions

    def answer(self, question: str, graph: KnowledgeGraph) -> QueryAnswer:
        conditions = self.parse(question)
        if "company" not in conditions:
            return QueryAnswer(question, conditions, [], "未识别到公司名称，请指明具体公司。")

        facts = graph.query(**conditions)
        # 用户问「营收」时研报可能只抽到「同比增速」；问「净利润」时可能只有「归母净利润」
        if not facts and "metric" in conditions:
            metric = conditions["metric"]
            candidates = [metric + "同比增速"]
            synonym = {"净利润": "归母净利润"}.get(metric)
            if synonym:
                candidates.append(synonym)
            for candidate in candidates:
                facts = graph.query(**dict(conditions, metric=candidate))
                if facts:
                    break
        if facts:
            desc = ", ".join(f"{k}={v}" for k, v in conditions.items())
            message = f"找到 {len(facts)} 条事实（条件: {desc}）"
        else:
            message = "未找到匹配事实，请检查公司名、指标名或时间。"
        return QueryAnswer(question=question, conditions=conditions, facts=facts, message=message)
