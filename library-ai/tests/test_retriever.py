import asyncio
from dataclasses import replace

from app.config import get_settings
from app.rag.embedder import EmbeddingUnavailable
from app.rag import retriever as retriever_module
from app.rag.retriever import retrieve


def test_keyword_retrieval_without_api_key():
    results = asyncio.run(retrieve("续借有什么限制", get_settings()))
    assert results
    assert all(item["mode"] == "keyword" for item in results)
    assert any("续借" in (item["section"] + item["text"]) for item in results)


def test_out_of_domain_question_has_no_citation():
    results = asyncio.run(retrieve("今天天气怎么样？", get_settings()))
    assert results == []


def test_credit_rule_retrieval():
    results = asyncio.run(retrieve("信用分低于60会怎样", get_settings()))
    assert results
    joined = " ".join(item["text"] for item in results)
    assert "60" in joined


def test_borrow_duration_question_hits_borrow_period():
    results = asyncio.run(retrieve("借书能借多久？", get_settings()))
    assert results
    assert results[0]["section"].endswith("借阅期限")
    assert "30 天" in results[0]["text"] or "30天" in results[0]["text"]


def test_opening_hours_question_hits_opening_hours_doc():
    results = asyncio.run(retrieve("图书馆几点开门？", get_settings()))
    assert results
    assert results[0]["source"] == "opening_hours.md"
    assert "7:00" in results[0]["text"]


def test_food_question_hits_reading_area_rules():
    results = asyncio.run(retrieve("可以带食物进自习室吗", get_settings()))
    assert results
    assert any("食品" in item["text"] for item in results)


def test_word_borrow_rule_retrieval():
    results = asyncio.run(retrieve("本科生最多借几本书", get_settings()))
    assert results
    joined = " ".join(item["text"] for item in results)
    assert "10 册" in joined or "10册" in joined
    assert results[0]["source"] == "borrow_rules.md"


def test_keyword_mode_ignores_embedding_key():
    settings = replace(get_settings(), embedding_api_key="test-key", rag_mode="hybrid")
    assert settings.retrieval_mode == "hybrid"
    results = asyncio.run(retrieve("续借有什么限制", settings=settings, top_k=3, mode="keyword"))
    assert results
    assert all(item["mode"] == "keyword" for item in results)


def test_hybrid_mode_fuses_keyword_and_vector(monkeypatch):
    settings = replace(get_settings(), embedding_api_key="test-key")
    keyword_hits = asyncio.run(
        retrieve("续借有什么限制", settings=settings, top_k=4, mode="keyword")
    )
    shared = keyword_hits[0]

    async def fake_vector(query, settings, top_k):
        return [
            dict(shared, score=0.9, distance=0.1, mode="vector"),
            {
                "index": 2,
                "text": "只被向量召回的内容",
                "source": "vector_only.md",
                "section": "向量 > 独有",
                "snippet": "",
                "score": 0.8,
                "distance": 0.2,
                "mode": "vector",
            },
        ]

    monkeypatch.setattr(retriever_module, "_vector_retrieve", fake_vector)
    results = asyncio.run(
        retrieve("续借有什么限制", settings=settings, top_k=3, mode="hybrid")
    )
    assert results
    assert all(item["mode"] == "hybrid" for item in results)
    assert results[0]["source"] == shared["source"]
    assert results[0]["section"] == shared["section"]
    assert any(item["source"] == "vector_only.md" for item in results)
    assert [item["index"] for item in results] == list(range(1, len(results) + 1))


def test_hybrid_falls_back_to_keyword_when_vector_unavailable(monkeypatch):
    settings = replace(get_settings(), embedding_api_key="test-key")

    async def boom(query, settings, top_k):
        raise EmbeddingUnavailable("down")

    monkeypatch.setattr(retriever_module, "_vector_retrieve", boom)
    results = asyncio.run(
        retrieve("续借有什么限制", settings=settings, top_k=3, mode="hybrid")
    )
    assert results
    assert all(item["mode"] == "keyword" for item in results)
