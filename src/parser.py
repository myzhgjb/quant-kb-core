"""研报解析器：把模拟研报文本按章节与空行切成段落。

真实研报是 PDF/HTML，抽取前都要先做结构化切分。这里用「【章节名】」作为
章节标记，用空行作为自然段边界，得到一个稳定的段落序列供后续抽取使用。
"""

from __future__ import annotations

import re
from typing import Iterable

from .models import Paragraph

SECTION_RE = re.compile(r"^【(.+?)】\s*(.*)$")


class ReportParser:
    """纯文本研报 -> list[Paragraph]。"""

    def parse(self, title: str, text: str) -> list[Paragraph]:
        paragraphs: list[Paragraph] = []
        section = "摘要"
        buffer: list[str] = []

        def flush() -> None:
            if not buffer:
                return
            body = "".join(buffer).strip()
            if body:
                paragraphs.append(
                    Paragraph(
                        index=len(paragraphs) + 1,
                        section=section,
                        text=body,
                        source=title,
                    )
                )
            buffer.clear()

        for raw in text.splitlines():
            line = raw.strip()
            if not line:
                flush()
                continue
            match = SECTION_RE.match(line)
            if match:
                flush()
                section = match.group(1)
                if match.group(2):
                    buffer.append(match.group(2))
                continue
            buffer.append(line)
        flush()
        return paragraphs

    def parse_many(self, reports: Iterable[tuple[str, str]]) -> list[Paragraph]:
        """批量解析多篇研报，段落 index 在每篇内重新计数。"""
        result: list[Paragraph] = []
        for title, text in reports:
            result.extend(self.parse(title, text))
        return result
