from pathlib import Path

from app.rag.loader import KnowledgeDoc, load_documents
from app.rag.splitter import split_document, split_documents

KNOWLEDGE_DIR = Path(__file__).resolve().parents[1] / "knowledge"


def test_split_by_second_level_heading():
    doc = KnowledgeDoc(
        source="rules.md",
        title="规则",
        text="# 规则\n\n## 借阅\n\n借期 30 天。\n\n## 续借\n\n只能续借一次。",
    )
    chunks = split_document(doc, max_chars=200, overlap=20)
    sections = [chunk.section for chunk in chunks]
    assert "规则 > 借阅" in sections
    assert "规则 > 续借" in sections
    assert all(chunk.id.startswith("rules.md#") for chunk in chunks)


def test_long_section_is_split_with_overlap_and_unique_ids():
    paragraph = "这是一段用于测试切分的规则文本。" * 8
    doc = KnowledgeDoc(
        source="long.md",
        title="长文",
        text=f"# 长文\n\n## 长节\n\n{paragraph}\n\n{paragraph}\n\n{paragraph}",
    )
    chunks = split_document(doc, max_chars=200, overlap=20)
    assert len(chunks) > 1
    assert len({chunk.id for chunk in chunks}) == len(chunks)
    assert all(len(chunk.text) <= 260 for chunk in chunks)


def test_table_is_kept_whole():
    rows = "\n".join(f"| 行{i} | 值{i} |" for i in range(40))
    doc = KnowledgeDoc(
        source="table.md",
        title="表格",
        text=f"# 表格\n\n## 数据\n\n{rows}",
    )
    chunks = split_document(doc, max_chars=100, overlap=10)
    table_chunks = [chunk for chunk in chunks if "行0" in chunk.text]
    assert table_chunks
    assert "行39" in table_chunks[0].text


def test_knowledge_files_load():
    docs = load_documents(KNOWLEDGE_DIR)
    names = {doc.source for doc in docs}
    assert {"borrow_rules.md", "reservation_rules.md", "credit_rules.md", "faq.md"} <= names
    assert all(doc.version for doc in docs)
    chunks = split_documents(docs)
    assert len(chunks) >= 20
