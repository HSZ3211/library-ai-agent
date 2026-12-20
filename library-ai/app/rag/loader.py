"""读取知识库 Markdown。

支持可选的前置元数据（front matter）：
---
title: 图书借阅规则
version: 1.0
updated: 2026-12-12
---
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_FRONT_MATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.S)
_H1_RE = re.compile(r"^#\s+(.+?)\s*$", re.M)


@dataclass(frozen=True)
class KnowledgeDoc:
    source: str
    title: str
    text: str
    version: str = "1"
    updated: str = ""


def _parse_front_matter(raw: str) -> tuple[dict[str, str], str]:
    meta: dict[str, str] = {}
    text = raw
    match = _FRONT_MATTER_RE.match(raw)
    if match:
        for line in match.group(1).splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                meta[key.strip().lower()] = value.strip().strip("\"'")
        text = raw[match.end() :]
    return meta, text


def load_documents(directory: str | Path) -> list[KnowledgeDoc]:
    directory = Path(directory)
    docs: list[KnowledgeDoc] = []
    if not directory.exists():
        return docs

    for path in sorted(directory.glob("*.md")):
        if path.name.startswith((".", "_")):
            continue
        raw = path.read_text(encoding="utf-8")
        meta, body = _parse_front_matter(raw)
        title = meta.get("title", "").strip()
        if not title:
            h1 = _H1_RE.search(body)
            title = h1.group(1).strip() if h1 else path.stem
        docs.append(
            KnowledgeDoc(
                source=path.name,
                title=title,
                text=body.strip(),
                version=meta.get("version", "1"),
                updated=meta.get("updated", ""),
            )
        )
    return docs
