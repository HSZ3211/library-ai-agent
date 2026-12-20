"""Markdown 切分。

规则（对应开发文档 10.2.3）：
1. 按 `##` 及更深的标题切分，标题路径写入 section；
2. 单节超过 max_chars 时按段落继续切，重叠 overlap 字；
3. 表格整块保留，不拆行；
4. chunk id 为 `{source}#{section}#{index}`。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.rag.loader import KnowledgeDoc

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_TABLE_LINE_RE = re.compile(r"^\s*\|")


@dataclass(frozen=True)
class Chunk:
    id: str
    source: str
    section: str
    index: int
    text: str
    version: str = "1"


def _is_table_block(lines: list[str]) -> bool:
    non_empty = [line for line in lines if line.strip()]
    return bool(non_empty) and all(_TABLE_LINE_RE.match(line) for line in non_empty)


def _blocks(text: str) -> list[str]:
    """按空行切成段落块；连续的表格行始终作为同一个块。"""
    blocks: list[str] = []
    current: list[str] = []
    in_table = False

    def flush() -> None:
        nonlocal current
        block = "\n".join(current).strip()
        if block:
            blocks.append(block)
        current = []

    for line in text.splitlines():
        table_line = bool(_TABLE_LINE_RE.match(line))
        if not line.strip():
            if in_table:
                # 表格结束，空行仍然作为块边界
                in_table = False
            flush()
            continue
        if table_line:
            in_table = True
            current.append(line.rstrip())
            continue
        if in_table:
            # 不规范的表格后紧跟正文，先结束表格块
            in_table = False
            flush()
        current.append(line.rstrip())
    flush()
    return blocks


def _split_section(
    source: str,
    section: str,
    index_start: int,
    text: str,
    max_chars: int,
    overlap: int,
    version: str,
) -> list[Chunk]:
    text = text.strip()
    if not text:
        return []

    if len(text) <= max_chars:
        return [
            Chunk(
                id=f"{source}#{section}#{index_start}",
                source=source,
                section=section,
                index=index_start,
                text=text,
                version=version,
            )
        ]

    parts: list[str] = []
    current = ""
    for block in _blocks(text):
        if not current:
            candidate = block
        else:
            candidate = f"{current}\n\n{block}"
        if len(candidate) <= max_chars:
            current = candidate
            continue

        if current:
            parts.append(current)

        # 表格块不拆；即使超过 max_chars 也整块保留。
        if _is_table_block(block.splitlines()) or len(block) > max_chars:
            parts.append(block)
            current = ""
            continue

        prefix = current[-overlap:].strip() if overlap and current else ""
        current = f"{prefix}\n\n{block}".strip() if prefix else block

    if current:
        parts.append(current)

    chunks: list[Chunk] = []
    for offset, part in enumerate(parts):
        part = part.strip()
        if not part:
            continue
        idx = index_start + offset
        chunks.append(
            Chunk(
                id=f"{source}#{section}#{idx}",
                source=source,
                section=section,
                index=idx,
                text=part,
                version=version,
            )
        )
    return chunks


def split_document(
    doc: KnowledgeDoc,
    max_chars: int = 600,
    overlap: int = 80,
) -> list[Chunk]:
    lines = doc.text.splitlines()
    path: dict[int, str] = {}
    current_section = doc.title
    current_lines: list[str] = []
    chunks: list[Chunk] = []
    section_counter: dict[str, int] = {}

    def flush() -> None:
        nonlocal current_lines
        text = "\n".join(current_lines).strip()
        current_lines = []
        if not text:
            return
        start = section_counter.get(current_section, 0)
        new_chunks = _split_section(
            doc.source,
            current_section,
            start,
            text,
            max_chars,
            overlap,
            doc.version,
        )
        if new_chunks:
            section_counter[current_section] = start + len(new_chunks)
            chunks.extend(new_chunks)

    for line in lines:
        heading = _HEADING_RE.match(line)
        if heading:
            level = len(heading.group(1))
            title = heading.group(2).strip()
            # 一级标题只是文档标题，不单独成节；二级及以下才切分。
            if level == 1:
                flush()
                path = {1: title}
                current_section = title
                continue
            flush()
            for old_level in [lv for lv in path if lv >= level]:
                del path[old_level]
            path[level] = title
            current_section = " > ".join(path[lv] for lv in sorted(path))
            continue
        current_lines.append(line)

    flush()

    if not chunks:
        chunks = _split_section(
            doc.source,
            doc.title,
            0,
            doc.text,
            max_chars,
            overlap,
            doc.version,
        )
    return chunks


def split_documents(
    docs: list[KnowledgeDoc],
    max_chars: int = 600,
    overlap: int = 80,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for doc in docs:
        chunks.extend(split_document(doc, max_chars=max_chars, overlap=overlap))
    return chunks
