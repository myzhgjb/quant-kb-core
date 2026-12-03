"""事实缓存：pickle 持久化 + 增量去重更新。

真实系统会把抽取结果落到数据库避免重复解析研报；这里用标准库 pickle
实现同样的「加载-合并-保存」语义，并用 Fact.key() 做幂等去重。
"""

from __future__ import annotations

import pickle
from pathlib import Path
from typing import Iterable

from .models import Fact


class FactCache:
    """可持久化的事实缓存。"""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else None
        self.facts: list[Fact] = []

    def merge(self, facts: Iterable[Fact]) -> int:
        """增量合并，返回实际新增条数。"""
        existing = {f.key() for f in self.facts}
        added = 0
        for fact in facts:
            if fact.key() in existing:
                continue
            existing.add(fact.key())
            self.facts.append(fact)
            added += 1
        return added

    def save(self, path: str | Path | None = None) -> Path:
        target = Path(path) if path else self.path
        if target is None:
            raise ValueError("未指定缓存文件路径")
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("wb") as f:
            pickle.dump(self.facts, f, protocol=pickle.HIGHEST_PROTOCOL)
        self.path = target
        return target

    def load(self, path: str | Path | None = None) -> int:
        """从磁盘加载并合并，返回新增条数；文件不存在抛 FileNotFoundError。"""
        target = Path(path) if path else self.path
        if target is None or not target.exists():
            raise FileNotFoundError(f"缓存文件不存在: {target}")
        with target.open("rb") as f:
            loaded = pickle.load(f)
        self.path = target
        return self.merge(loaded)

    def __len__(self) -> int:
        return len(self.facts)
