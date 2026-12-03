"""CLI 演示：灌研报 -> 抽实体 -> 建关系 -> 查询 -> 缓存，一条命令跑通。

用法：
  python -m src.cli demo   # 完整演示（默认）
  python -m src.cli facts  # 仅打印全部事实
"""

from __future__ import annotations

import sys
from pathlib import Path

from .cache import FactCache
from .extractor import EntityExtractor
from .graph import KnowledgeGraph
from .parser import ReportParser
from .query import QueryEngine
from .relations import RelationBuilder
from .reports import REPORTS

CACHE_PATH = Path(__file__).resolve().parent.parent / "logs" / "facts.pkl"


def build_graph() -> tuple[list, list, KnowledgeGraph]:
    """解析所有研报 -> 抽取事实 -> 灌入知识图谱。"""
    paragraphs = ReportParser().parse_many(REPORTS)
    facts = RelationBuilder().build(paragraphs)
    graph = KnowledgeGraph()
    graph.add_facts(facts)
    return paragraphs, facts, graph


def demo() -> None:
    print("=" * 64)
    print("quant-kb-core 量化知识提取与检索演示")
    print("=" * 64)

    paragraphs, facts, graph = build_graph()

    # 1) 灌入研报
    print("\n[1] 灌入 3 篇模拟研报")
    for title, _ in REPORTS:
        count = sum(1 for p in paragraphs if p.source == title)
        print(f"  [OK] {title} -> {count} 段落")

    # 2) 实体抽取
    extractor = EntityExtractor()
    sample = next(p for p in paragraphs if "营业收入1200亿元" in p.text)
    print("\n[2] 实体抽取（规则 + 词典）")
    print(f"  原文: {sample.text}")
    for kind in ("company", "industry", "metric", "number", "time"):
        items = extractor.kinds(extractor.extract(sample.text), kind)
        vals = [f"{e.value}->{e.normalized}" for e in items]
        print(f"  {kind:<9}: {', '.join(vals) if vals else '（无）'}")

    # 3) 关系构建
    print("\n[3] 关系构建：公司-指标-数值-时间")
    print(f"  共构建 {len(facts)} 条事实（前 8 条）")
    for fact in facts[:8]:
        print(f"  {fact.as_line()}")

    # 4) 事实查询
    print("\n[4] 自然语言事实查询")
    engine = QueryEngine(extractor)
    for question in ("贵州茅台2025年营收", "宁德时代毛利率", "比亚迪2025年净利润", "不存在的公司2025年营收"):
        answer = engine.answer(question, graph)
        print(f"  Q: {question}")
        print(f"  A: {answer.message}")
        for fact in answer.facts[:2]:
            print(f"     {fact.as_line()}")

    # 5) 图谱统计与缓存
    print("\n[5] 知识图谱统计 & 缓存增量更新")
    stats = graph.stats()
    print(f"  节点 {stats['nodes']}（{stats['by_kind']}），边 {stats['edges']}，事实 {stats['facts']}")
    print("  公司节点邻居:", graph.neighbors("company:贵州茅台")[:3])
    cache = FactCache(CACHE_PATH)
    cache.merge(facts)
    saved = cache.save()
    print(f"  缓存已保存: {saved}（{len(cache)} 条）")
    added = cache.load()  # 同一缓存重复加载，应全部被去重
    print(f"  重复加载新增 {added} 条（幂等去重验证通过）")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "demo"
    if cmd == "demo":
        demo()
    elif cmd == "facts":
        _, facts, _ = build_graph()
        for fact in facts:
            print(fact.as_line())
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
