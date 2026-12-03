"""quant-kb-core 单元测试：解析、抽取、关系、图查询、缓存、事实查询。

运行：python -m unittest discover -s tests -v
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.cache import FactCache  # noqa: E402
from src.cli import build_graph  # noqa: E402
from src.extractor import EntityExtractor, normalize_time  # noqa: E402
from src.graph import KnowledgeGraph  # noqa: E402
from src.models import Fact, Paragraph  # noqa: E402
from src.parser import ReportParser  # noqa: E402
from src.query import QueryEngine  # noqa: E402
from src.relations import RelationBuilder  # noqa: E402
from src.reports import REPORTS  # noqa: E402


class TestParser(unittest.TestCase):
    def test_sections_and_paragraphs(self):
        paragraphs = ReportParser().parse(*REPORTS[0])
        self.assertEqual(len(paragraphs), 3)
        self.assertEqual([p.section for p in paragraphs], ["公司概况", "财务表现", "经营展望"])
        self.assertEqual([p.index for p in paragraphs], [1, 2, 3])

    def test_parse_many(self):
        paragraphs = ReportParser().parse_many(REPORTS)
        self.assertEqual(len(paragraphs), 9)
        self.assertEqual(len({p.source for p in paragraphs}), 3)


class TestExtractor(unittest.TestCase):
    def setUp(self):
        self.ex = EntityExtractor()

    def test_company_and_industry(self):
        entities = self.ex.extract("贵州茅台属于食品饮料行业")
        companies = self.ex.kinds(entities, "company")
        industries = self.ex.kinds(entities, "industry")
        self.assertEqual(companies[0].normalized, "贵州茅台")
        self.assertIn("食品饮料", [e.normalized for e in industries])

    def test_metric_alias_normalization(self):
        entities = self.ex.extract("营收增长23%，归母净利润300亿元，ROE为15%")
        metrics = [e.normalized for e in self.ex.kinds(entities, "metric")]
        self.assertEqual(metrics, ["营业收入", "归母净利润", "ROE"])
        self.assertNotIn("净利润", metrics)  # 短别名被长别名覆盖

    def test_number_and_time(self):
        entities = self.ex.extract("2025年三季度营收1200亿元")
        numbers = self.ex.kinds(entities, "number")
        times = self.ex.kinds(entities, "time")
        self.assertTrue(any(n.value == "1200" and n.normalized == "亿元" for n in numbers))
        self.assertEqual(times[0].normalized, "2025Q3")
        self.assertEqual(normalize_time("2025", "全年"), "2025FY")

    def test_clauses(self):
        clauses = self.ex.clauses("营收增长23%，净利润增长18%。毛利率30%")
        self.assertEqual(len(clauses), 3)


class TestRelationBuilder(unittest.TestCase):
    def test_growth_fact(self):
        para = Paragraph(1, "财务表现", "2025年三季度，贵州茅台营业收入同比增长23%。", "R1")
        facts = RelationBuilder().build([para])
        self.assertEqual(len(facts), 1)
        fact = facts[0]
        self.assertEqual((fact.company, fact.metric, fact.value, fact.unit, fact.period),
                         ("贵州茅台", "营业收入同比增速", 23.0, "%", "2025Q3"))

    def test_decline_negative(self):
        para = Paragraph(1, "财务表现", "2025年三季度，宁德时代营业收入同比下降5%。", "R2")
        facts = RelationBuilder().build([para])
        self.assertEqual(facts[0].value, -5.0)

    def test_context_inheritance(self):
        paragraphs = [
            Paragraph(1, "概况", "贵州茅台属于食品饮料行业，2025年二季度。", "R1"),
            Paragraph(2, "财务", "营业收入1200亿元，毛利率30%。", "R1"),
        ]
        facts = RelationBuilder().build(paragraphs)
        self.assertEqual(len(facts), 2)
        self.assertTrue(all(f.company == "贵州茅台" and f.period == "2025Q2" for f in facts))

    def test_build_from_reports(self):
        paragraphs = ReportParser().parse_many(REPORTS)
        facts = RelationBuilder().build(paragraphs)
        self.assertGreaterEqual(len(facts), 12)
        self.assertEqual(len({f.company for f in facts}), 3)


class TestKnowledgeGraph(unittest.TestCase):
    def setUp(self):
        self.graph = KnowledgeGraph()
        self.fact = Fact("贵州茅台", "毛利率", 91.5, "%", "2025Q3", "R1")
        self.graph.add_fact(self.fact)

    def test_query_conditions(self):
        self.assertEqual(self.graph.query(company="贵州茅台"), [self.fact])
        self.assertEqual(self.graph.query(company="贵州茅台", period="2025"), [self.fact])
        self.assertEqual(self.graph.query(metric="不存在"), [])

    def test_query_by_entity_and_neighbors(self):
        self.assertEqual(self.graph.query_by_entity("毛利率", "metric"), [self.fact])
        self.assertEqual(self.graph.query_by_entity("91.5%"), [self.fact])
        neighbors = self.graph.neighbors("company:贵州茅台")
        self.assertTrue(any("指标" in n for n in neighbors))

    def test_stats(self):
        stats = self.graph.stats()
        self.assertEqual((stats["nodes"], stats["edges"], stats["facts"]), (4, 3, 1))
        self.assertEqual(stats["by_kind"]["company"], 1)


class TestFactCache(unittest.TestCase):
    def test_pickle_and_incremental(self):
        facts = [
            Fact("A", "营收", 1.0, "亿元", "2025"),
            Fact("B", "营收", 2.0, "亿元", "2025"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "facts.pkl"
            cache = FactCache(path)
            self.assertEqual(cache.merge(facts), 2)
            self.assertEqual(cache.merge(facts), 0)  # 幂等
            saved = cache.save()
            other = FactCache(saved)
            self.assertEqual(other.load(), 2)
            self.assertEqual(len(other), 2)
            with self.assertRaises(FileNotFoundError):
                FactCache(Path(tmp) / "nope.pkl").load()


class TestQueryEngine(unittest.TestCase):
    def setUp(self):
        _, _, self.graph = build_graph()
        self.engine = QueryEngine()

    def test_parse_question(self):
        conditions = self.engine.parse("贵州茅台2025年营收")
        self.assertEqual(conditions["company"], "贵州茅台")
        self.assertEqual(conditions["metric"], "营业收入")
        self.assertEqual(conditions["period"], "2025")

    def test_answer_success(self):
        answer = self.engine.answer("贵州茅台2025年营收", self.graph)
        self.assertEqual(len(answer.facts), 1)
        self.assertIn("找到 1 条事实", answer.message)
        self.assertAlmostEqual(answer.facts[0].value, 23.0)

    def test_answer_synonym_fallback(self):
        answer = self.engine.answer("比亚迪2025年净利润", self.graph)
        self.assertEqual(len(answer.facts), 1)
        self.assertEqual(answer.facts[0].metric, "归母净利润")

    def test_answer_no_company(self):
        answer = self.engine.answer("2025年营收", self.graph)
        self.assertEqual(answer.facts, [])
        self.assertIn("未识别到公司", answer.message)


if __name__ == "__main__":
    unittest.main()
