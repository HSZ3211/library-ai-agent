"""检索：优先向量检索，未配置 Embedding / Chroma 不可用时降级为关键词检索。

返回的每个 chunk 都带 [1]..[n] 编号，供提示词与前端引用使用。
"""

from __future__ import annotations

import logging
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.config import Settings, get_settings
from app.rag.embedder import Embedder, EmbeddingUnavailable
from app.rag.indexer import IndexUnavailable, get_collection
from app.rag.loader import load_documents
from app.rag.splitter import Chunk, split_documents

logger = logging.getLogger(__name__)

_CJK_RUN_RE = re.compile(r"[一-鿿]+")
_WORD_RE = re.compile(r"[a-z0-9]+")

# 高频虚词/泛化词不做匹配，避免“图书馆几点开门”之类的问题误命中。
_STOP_CHARS = set(
    "的了吗呢吧啊是在有和与及或我你他她它这那哪个些就都也很还要能可以请问一下怎么如何什么为"
)
_STOP_TOKENS = {
    "图书",
    "书馆",
    "图书馆",
    "系统",
    "我们",
    "你们",
    "一下",
    "什么",
    "怎么",
    "如何",
    "可以",
    "能不",
    "不能",
    "相关",
    # 跨词边界的偶然双字组合，避免“几点开门”误命中“整点开始”。
    "点开",
    # 泛化日期词不构成领域相关性，避免“今天天气”命中预约日期。
    "今天",
    "明天",
    "后天",
    "大后天",
    "现在",
    # 泛化场所词不构成领域相关性，避免“可以带食物进自习室吗”误命中规则文档。
    "自习",
    "习室",
    "座位",
    "么办",
    "读者",
    "同学",
}
_DOMAIN_STOP_CHARS = set("图书馆")

# 领域同义词扩展：把口语化问法映射到规则文档中的用词。
# 仅用于关键词检索的查询侧扩展，不改变索引内容。
_QUERY_EXPANSIONS: dict[str, list[str]] = {
    "借书": ["借阅", "借期", "30天", "90天"],
    "借多久": ["借期", "30天", "90天"],
    "能借多久": ["借期", "30天", "90天"],
    "多久": ["期限", "借期"],
    "续借": ["续借", "30天", "文学类图书不得续借"],
    "逾期费": ["逾期罚金", "超期占用费", "0.1元"],
    "罚金": ["逾期罚金", "超期占用费", "缴清"],
    "罚款": ["罚金", "超期占用费", "缴纳"],
    "缴纳": ["缴纳", "服务台", "校园卡"],
    "信用分": ["信用分", "扣分", "加分"],
    "信用": ["信用分", "扣分", "加分"],
    "扣分": ["扣分", "逾期", "爽约", "10分"],
    "加分": ["加分", "按时归还", "按时签到"],
    "恢复": ["恢复", "加分", "按时归还"],
    "别人": ["帮别人", "本人"],
    "代约": ["帮别人", "本人"],
    "签到": ["签到", "签到码", "30分钟"],
    "爽约": ["爽约", "10分"],
    "开放时间": ["开放时间", "开馆时间", "7:00", "22:00"],
    "开门": ["开放时间", "闭馆", "7:00"],
    "闭馆": ["闭馆", "开放时间"],
    "周末": ["周五", "周六"],
    "取消": ["取消", "开始时间之前", "馆员"],
    "还书": ["归还", "借还"],
    "还书流程": ["借还", "归还", "服务台"],
    "上限": ["10册", "20册", "3册", "5册"],
    "几本": ["10册", "20册", "3册", "5册"],
    "时段": ["14", "08:00", "22:00"],
}


def _expand_query(query: str) -> str:
    extra: list[str] = []
    for key, values in _QUERY_EXPANSIONS.items():
        if key in query:
            extra.extend(values)
    return query + (" " + " ".join(extra) if extra else "")


def _tokens(text: str) -> set[str]:
    text = text.lower()
    tokens: set[str] = set()
    for run in _CJK_RUN_RE.findall(text):
        for char in run:
            if char not in _STOP_CHARS and char not in _DOMAIN_STOP_CHARS:
                tokens.add(char)
        for i in range(len(run) - 1):
            bigram = run[i : i + 2]
            if bigram not in _STOP_TOKENS:
                tokens.add(bigram)
    for word in _WORD_RE.findall(text):
        if len(word) >= 2 or word.isdigit():
            tokens.add(word)
    return {t for t in tokens if t not in _STOP_TOKENS}


def _is_meaningful(token: str) -> bool:
    """至少是中文双字词或英文/数字词，单字不构成检索依据。"""
    if re.fullmatch(r"[a-z0-9]{2,}", token):
        return True
    return bool(re.fullmatch(r"[一-鿿]{2,}", token))


def _dir_stamp(directory: Path) -> str:
    try:
        files = sorted(directory.glob("*.md"))
        return "|".join(f"{p.name}:{p.stat().st_mtime_ns}" for p in files)
    except OSError:
        return "missing"


@lru_cache(maxsize=8)
def _load_chunks_cached(directory: str, _stamp: str, max_chars: int, overlap: int) -> tuple[Chunk, ...]:
    docs = load_documents(Path(directory))
    return tuple(split_documents(docs, max_chars=max_chars, overlap=overlap))


def load_chunks(settings: Settings | None = None) -> list[Chunk]:
    settings = settings or get_settings()
    directory = settings.knowledge_dir
    return list(
        _load_chunks_cached(
            str(directory),
            _dir_stamp(directory),
            settings.rag_chunk_max_chars,
            settings.rag_chunk_overlap,
        )
    )


def clear_chunk_cache() -> None:
    _load_chunks_cached.cache_clear()


def _snippet(text: str, query_tokens: set[str], limit: int = 240) -> str:
    clean = re.sub(r"\s+", " ", text).strip()
    if len(clean) <= limit:
        return clean
    position = -1
    for token in sorted(query_tokens, key=len, reverse=True):
        if not _is_meaningful(token):
            continue
        position = clean.find(token)
        if position >= 0:
            break
    if position < 0:
        return clean[:limit] + "…"
    start = max(0, position - 60)
    end = min(len(clean), start + limit)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(clean) else ""
    return f"{prefix}{clean[start:end]}{suffix}"


def _token_weight(tokens: set[str]) -> float:
    """双字/英文/数字词权重 1.0，单字权重 0.25：单字命中只作辅助证据。"""
    return sum(1.0 if _is_meaningful(token) else 0.25 for token in tokens)


def _keyword_retrieve(
    query: str,
    chunks: list[Chunk],
    top_k: int,
    min_score: float,
) -> list[dict[str, Any]]:
    query_tokens = _tokens(_expand_query(query))
    if not query_tokens:
        return []
    norm = max(_token_weight(query_tokens), 1.0)

    scored: list[tuple[float, Chunk]] = []
    for chunk in chunks:
        section_tokens = _tokens(chunk.section)
        body_tokens = _tokens(chunk.text)
        body_hits = query_tokens & body_tokens
        section_hits = query_tokens & section_tokens
        hits = body_hits | section_hits
        if not hits:
            continue
        # 必须有至少一个双字词命中，避免单字带来的虚假相关。
        if not any(_is_meaningful(token) for token in hits):
            continue
        score = (_token_weight(body_hits) + 1.2 * _token_weight(section_hits)) / norm
        if score < min_score:
            continue
        scored.append((score, chunk))

    scored.sort(key=lambda item: (-item[0], item[1].source, item[1].index))
    results: list[dict[str, Any]] = []
    for score, chunk in scored[:top_k]:
        results.append(
            {
                "index": len(results) + 1,
                "text": chunk.text,
                "source": chunk.source,
                "section": chunk.section,
                "snippet": _snippet(chunk.text, query_tokens),
                "score": round(score, 4),
                "distance": None,
                "mode": "keyword",
            }
        )
    return results


async def _vector_retrieve(
    query: str,
    settings: Settings,
    top_k: int,
) -> list[dict[str, Any]]:
    embedder = Embedder(settings)
    query_vector = await embedder.embed_query(query)
    collection = get_collection(settings)
    response = collection.query(
        query_embeddings=[query_vector],
        n_results=top_k,
        include=["documents", "metadatas", "distances"],
    )
    documents = (response.get("documents") or [[]])[0]
    metadatas = (response.get("metadatas") or [[]])[0]
    distances = (response.get("distances") or [[]])[0]

    results: list[dict[str, Any]] = []
    for i, document in enumerate(documents):
        distance = distances[i] if i < len(distances) else None
        # 文档约定：余弦距离超过阈值即丢弃。
        if distance is not None and distance > settings.rag_score_threshold:
            continue
        meta = metadatas[i] if i < len(metadatas) and metadatas[i] else {}
        text = document or ""
        results.append(
            {
                "index": len(results) + 1,
                "text": text,
                "source": str(meta.get("source", "")),
                "section": str(meta.get("section", "")),
                "snippet": _snippet(text, _tokens(query)),
                "score": round(1.0 - float(distance), 4) if distance is not None else None,
                "distance": float(distance) if distance is not None else None,
                "mode": "vector",
            }
        )
    return results


_RRF_K = 60


def _reset_indexes(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    for i, item in enumerate(items, start=1):
        item["index"] = i
    return items


async def _hybrid_retrieve(
    query: str,
    settings: Settings,
    top_k: int,
) -> list[dict[str, Any]]:
    """关键词 + 向量双路召回，Reciprocal Rank Fusion（k=60）融合后取 Top-K。"""
    chunks = load_chunks(settings)
    keyword_hits = _keyword_retrieve(
        query, chunks, top_k * 2, settings.rag_keyword_min_score
    )
    vector_hits: list[dict[str, Any]] = []
    try:
        vector_hits = await _vector_retrieve(query, settings, top_k * 2)
    except (EmbeddingUnavailable, IndexUnavailable) as exc:
        logger.warning("混合检索的向量路不可用，仅使用关键词结果: %s", exc)
    except Exception:  # noqa: BLE001
        logger.warning("混合检索的向量路失败，仅使用关键词结果", exc_info=True)
    if not vector_hits:
        return _reset_indexes(keyword_hits[:top_k])

    merged: dict[tuple[str, str, str], dict[str, Any]] = {}
    keyword_ranks: dict[tuple[str, str, str], int] = {}
    vector_ranks: dict[tuple[str, str, str], int] = {}
    for rank, item in enumerate(keyword_hits, start=1):
        key = (item["source"], item["section"], item["text"])
        if key not in merged:
            merged[key] = {**item, "mode": "hybrid"}
        keyword_ranks.setdefault(key, rank)
    for rank, item in enumerate(vector_hits, start=1):
        key = (item["source"], item["section"], item["text"])
        if key not in merged:
            merged[key] = {**item, "mode": "hybrid"}
        else:
            merged[key]["distance"] = item.get("distance")
        vector_ranks.setdefault(key, rank)

    for key, item in merged.items():
        score = 0.0
        if key in keyword_ranks:
            score += 1.0 / (_RRF_K + keyword_ranks[key])
        if key in vector_ranks:
            score += 1.0 / (_RRF_K + vector_ranks[key])
        item["score"] = round(score, 6)

    ranked = sorted(merged.values(), key=lambda entry: -float(entry["score"]))[:top_k]
    return _reset_indexes(ranked)


def _keyword_or_empty(
    query: str,
    settings: Settings,
    top_k: int,
) -> list[dict[str, Any]]:
    try:
        chunks = load_chunks(settings)
    except Exception:  # noqa: BLE001
        logger.exception("知识库加载失败")
        return []
    return _keyword_retrieve(query, chunks, top_k, settings.rag_keyword_min_score)


async def retrieve(
    query: str,
    settings: Settings | None = None,
    top_k: int | None = None,
    mode: str | None = None,
) -> list[dict[str, Any]]:
    """检索入口。

    mode: auto（默认，配置了 Embedding 用向量，否则关键词）/
    keyword / vector / hybrid。未配置 Embedding 或向量路失败时一律降级为关键词。
    """
    settings = settings or get_settings()
    query = (query or "").strip()
    if not query:
        return []
    top_k = top_k or settings.rag_top_k
    requested = (mode or settings.rag_mode or "auto").strip().lower()
    if requested not in {"auto", "keyword", "vector", "hybrid"}:
        requested = "auto"

    if requested == "keyword":
        return _keyword_or_empty(query, settings, top_k)

    if requested == "hybrid":
        if settings.embedding_configured:
            try:
                results = await _hybrid_retrieve(query, settings, top_k)
                if results:
                    return results
            except Exception:  # noqa: BLE001
                logger.warning("混合检索失败，降级为关键词检索", exc_info=True)
        return _keyword_or_empty(query, settings, top_k)

    # vector / auto
    if settings.embedding_configured:
        try:
            results = await _vector_retrieve(query, settings, top_k)
            if results:
                return results
        except (EmbeddingUnavailable, IndexUnavailable) as exc:
            logger.warning("向量检索不可用，降级为关键词检索: %s", exc)
        except Exception:  # noqa: BLE001
            logger.warning("向量检索失败，降级为关键词检索", exc_info=True)

    return _keyword_or_empty(query, settings, top_k)


def public_citations(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """去掉 prompt 用的全文，只保留前端可展示的引用元数据。"""
    return [
        {
            "index": c["index"],
            "source": c["source"],
            "section": c["section"],
            "snippet": c["snippet"],
            "distance": c.get("distance"),
        }
        for c in chunks
    ]
