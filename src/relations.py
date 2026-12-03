"""关系构建：从段落中生成「公司-指标-数值-时间」四元组事实。

核心规则：
- 每个小句中，指标与最近的数值配对（带单位的数值优先）
- 「同比增长 23%」归一为「指标同比增速 = 23%」，下降取负值
- 小句缺公司/时间时，继承所在段落乃至上下文的最新公司/时间
"""

from __future__ import annotations

from .extractor import EntityExtractor
from .models import Fact, Paragraph

GROWTH_WORDS = ("同比", "增长", "提升", "增加")
DECLINE_WORDS = ("下降", "下滑", "减少")


class RelationBuilder:
    """把带实体的段落转成事实列表。"""

    def __init__(self, extractor: EntityExtractor | None = None, default_period: str = "2025FY"):
        self.extractor = extractor or EntityExtractor()
        self.default_period = default_period

    def build(self, paragraphs: list[Paragraph]) -> list[Fact]:
        facts: list[Fact] = []
        seen: set[tuple] = set()
        ctx_company = ""
        ctx_period = self.default_period

        for para in paragraphs:
            entities = self.extractor.extract(para.text)
            companies = self.extractor.kinds(entities, "company")
            times = self.extractor.kinds(entities, "time")
            if companies:
                ctx_company = companies[0].normalized
            if times:
                ctx_period = times[0].normalized

            for clause in self.extractor.clauses(para.text):
                items = self.extractor.extract(clause)
                metrics = self.extractor.kinds(items, "metric")
                numbers = self.extractor.kinds(items, "number")
                if not metrics or not numbers:
                    continue
                local_company = self.extractor.kinds(items, "company")
                local_time = self.extractor.kinds(items, "time")
                company = local_company[0].normalized if local_company else ctx_company
                period = local_time[0].normalized if local_time else ctx_period
                if not company:
                    continue

                # 带单位的数字更可能是财务指标值（年份数字通常无单位）
                candidates = [n for n in numbers if n.normalized] or numbers
                growth = any(w in clause for w in GROWTH_WORDS)
                decline = any(w in clause for w in DECLINE_WORDS)

                for metric in metrics:
                    number = min(candidates, key=lambda n: abs(n.start - metric.end))
                    value = float(number.value)
                    if decline:
                        value = -abs(value)
                    name = metric.normalized
                    if growth and number.normalized == "%":
                        name += "同比增速"
                    fact = Fact(
                        company=company,
                        metric=name,
                        value=value,
                        unit=number.normalized,
                        period=period,
                        source=para.source,
                        confidence=1.0 if local_company and local_time else 0.9,
                    )
                    if fact.key() not in seen:
                        seen.add(fact.key())
                        facts.append(fact)
        return facts
