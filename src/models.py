"""核心数据结构：段落、实体、事实四元组。

dataclass 定义在顶层模块，保证 pickle 持久化后仍能正常反序列化。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Paragraph:
    """研报中的一个段落（按章节标题或空行切分）。"""

    index: int
    section: str
    text: str
    source: str = ""


@dataclass(frozen=True)
class Entity:
    """从文本中抽取的实体。

    kind 取 company / industry / metric / number / time；
    value 是原文片段，normalized 是归一后的标准值（number 的 normalized 存单位）。
    """

    kind: str
    value: str
    normalized: str
    start: int = 0
    end: int = 0


@dataclass(frozen=True)
class Fact:
    """公司-指标-数值-时间四元组，即知识图谱中的一条事实。"""

    company: str
    metric: str
    value: float
    unit: str
    period: str
    source: str = ""
    confidence: float = 1.0

    def key(self) -> tuple:
        """缓存去重键：同一公司/指标/数值/单位/时间视为同一条事实。"""
        return (self.company, self.metric, self.value, self.unit, self.period)

    def as_line(self) -> str:
        return f"{self.company} | {self.metric} | {self.value}{self.unit} | {self.period}"
