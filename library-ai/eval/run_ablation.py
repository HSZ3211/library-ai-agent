#!/usr/bin/env python3
"""检索消融实验：关键词检索 vs 向量检索 vs 混合检索（RRF）。

对应论文第 5 章（RAG）的实验数据，在留出集 `eval/heldout/qa_set.jsonl`
（70 题）上对比三种检索配置，输出 Recall@k、MRR、引用准确率、回答正确率、
95% Bootstrap 置信区间与失败样例。

- 关键词检索：不依赖任何外部服务，随时可跑；
- 向量检索 / 混合检索：需要 `.env` 中配置 `EMBEDDING_API_KEY`、安装 chromadb，
  并调用 Embedding 接口建立 Chroma 索引（脚本默认会在索引缺失时重建）。

用法：
  cd library-ai
  python eval/run_ablation.py                       # 留出集 3 种模式
  python eval/run_ablation.py --dataset dev         # 开发集消融（对照）
  python eval/run_ablation.py --rebuild-index       # 强制重建向量索引
  python eval/run_ablation.py --modes keyword,vector
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
EVAL_DIR = Path(__file__).resolve().parent
if str(EVAL_DIR) not in sys.path:
    sys.path.insert(0, str(EVAL_DIR))

from app.common import timeutil  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.rag.indexer import collection_count, rebuild_index  # noqa: E402
from app.rag.retriever import load_chunks  # noqa: E402
from run_eval import eval_qa, load_jsonl, pct, ratio  # noqa: E402

ALL_MODES = ("keyword", "vector", "hybrid")
BOOTSTRAP_ROUNDS = 1000
BOOTSTRAP_SEED = 20261218


def bootstrap_ci(
    details: List[Dict[str, Any]],
    getter,
    *,
    rounds: int = BOOTSTRAP_ROUNDS,
    seed: int = BOOTSTRAP_SEED,
) -> Tuple[float, float]:
    """对单题得分向量做 Bootstrap 重采样，返回 95% 置信区间。"""
    n = len(details)
    if n == 0:
        return 0.0, 0.0
    values = [float(getter(d)) for d in details]
    rng = random.Random(seed)
    means: List[float] = []
    for _ in range(rounds):
        total = 0.0
        for _ in range(n):
            total += values[rng.randrange(n)]
        means.append(total / n)
    means.sort()
    low = means[int(0.025 * (rounds - 1))]
    high = means[int(0.975 * (rounds - 1))]
    return round(low, 4), round(high, 4)


def metric_ci(details: List[Dict[str, Any]], metric: str) -> Tuple[float, float]:
    getters = {
        "recall_at_1": lambda d: d["first_relevant_rank"] == 1,
        "recall_at_3": lambda d: d["first_relevant_rank"] is not None
        and d["first_relevant_rank"] <= 3,
        "recall_at_k": lambda d: d["recall_hit"],
        "mrr": lambda d: d["reciprocal_rank"],
        "citation_accuracy": lambda d: d["citation_hit"],
        "answer_correctness": lambda d: d["answer_ok"],
    }
    return bootstrap_ci(details, getters[metric])


def _format_ci(value: float, ci: Tuple[float, float], is_rate: bool = True) -> str:
    if is_rate:
        return f"{value * 100:.1f}% [{ci[0] * 100:.1f}, {ci[1] * 100:.1f}]"
    return f"{value:.3f} [{ci[0]:.3f}, {ci[1]:.3f}]"


def _check_vector_ready(settings) -> Optional[str]:
    """返回 None 表示可以跑向量检索；否则返回跳过原因。"""
    if not settings.embedding_configured:
        return "未配置 EMBEDDING_API_KEY（.env 中留空）"
    try:
        from app.rag.indexer import vector_available
    except Exception as exc:  # noqa: BLE001
        return f"索引模块不可用: {exc}"
    if not vector_available(settings):
        return "Chroma 未安装或无法打开本地索引目录"
    return None


def _prepare_index(settings, rebuild: bool) -> Optional[str]:
    """确保向量索引与当前知识库一致；返回 None 成功，否则返回失败原因。"""
    try:
        chunks = load_chunks(settings)
        count = collection_count(settings)
    except Exception as exc:  # noqa: BLE001
        return f"读取向量索引失败: {exc}"
    if rebuild or count != len(chunks):
        try:
            result = asyncio.run(rebuild_index(settings))
        except Exception as exc:  # noqa: BLE001
            return f"重建向量索引失败: {exc}"
        print(
            f"[index] 已重建向量索引: documents={result.get('documents')} "
            f"chunks={result.get('chunks')} collection={result.get('collection')}"
        )
    else:
        print(f"[index] 复用已有向量索引: chunks={count}")
    return None


def _effective_check(details: List[Dict[str, Any]], mode: str) -> Dict[str, int]:
    """统计命中结果的实际 mode，识别向量路失败后静默降级为关键词的题。"""
    no_hit = 0
    fallback = 0
    for detail in details:
        modes = detail.get("hit_modes") or []
        if not modes:
            no_hit += 1
            continue
        if mode in {"vector", "hybrid"} and mode not in modes:
            fallback += 1
    return {"fallback_queries": fallback, "no_hit_queries": no_hit}


def render_markdown(result: Dict[str, Any]) -> str:
    meta = result["meta"]
    runs = result["runs"]
    lines: List[str] = [
        "# 检索消融实验结果（关键词 / 向量 / 混合）",
        "",
        f"- 运行时间：{meta['generated_at']}",
        f"- 数据集：{meta['dataset']}（{meta['data_file']}，{meta['n']} 题）",
        f"- Top-K：{meta['top_k']}",
        f"- Embedding 模型：{meta['embedding_model'] or '未配置'}",
        f"- 知识库分块：文档 {meta['documents']} 篇 / 分块 {meta['chunks']} 个",
        f"- 向量索引分块：{meta['vector_chunks']}",
        f"- 混合检索融合：RRF（k=60），关键词 Top-2K 与向量 Top-2K 融合",
        f"- 置信区间：Bootstrap {BOOTSTRAP_ROUNDS} 次重采样（seed={BOOTSTRAP_SEED}）",
        "",
    ]
    skipped = result.get("skipped") or {}
    if skipped:
        lines += ["## 跳过说明", ""]
        for mode, reason in skipped.items():
            lines.append(f"- `{mode}`：{reason}")
        lines.append("")

    lines += [
        "## 1. 总体指标",
        "",
        "| 模式 | 题数 | Recall@1 | Recall@3 | Recall@4 | MRR | 引用准确率 | 回答正确率 | 降级题数 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for run in runs:
        m = run["metrics"]
        fallback = run.get("fallback_queries", 0)
        lines.append(
            f"| {run['mode']} | {m['n']} | {pct(m['recall_at_1'])} | {pct(m['recall_at_3'])} | "
            f"{pct(m['recall_at_k'])} | {m['mrr']:.3f} | {pct(m['citation_accuracy'])} | "
            f"{pct(m['answer_correctness'])} | {fallback} |"
        )

    lines += [
        "",
        "## 2. 95% 置信区间",
        "",
        "| 模式 | Recall@4 | MRR | 引用准确率 | 回答正确率 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for run in runs:
        m = run["metrics"]
        ci = run["ci"]
        lines.append(
            f"| {run['mode']} | {_format_ci(m['recall_at_k'], ci['recall_at_k'])} | "
            f"{_format_ci(m['mrr'], ci['mrr'], is_rate=False)} | "
            f"{_format_ci(m['citation_accuracy'], ci['citation_accuracy'])} | "
            f"{_format_ci(m['answer_correctness'], ci['answer_correctness'])} |"
        )

    base = next((run for run in runs if run["mode"] == "keyword"), None)
    section_no = 3
    if base and len(runs) > 1:
        lines += [
            "",
            f"## {section_no}. 相对关键词基线的变化",
            "",
            "| 模式 | ΔRecall@4 | ΔMRR | Δ引用准确率 | Δ回答正确率 |",
            "| --- | --- | --- | --- | --- |",
        ]
        for run in runs:
            if run["mode"] == "keyword":
                continue
            m, b = run["metrics"], base["metrics"]
            lines.append(
                f"| {run['mode']} | {(m['recall_at_k'] - b['recall_at_k']) * 100:+.1f} pp | "
                f"{m['mrr'] - b['mrr']:+.3f} | "
                f"{(m['citation_accuracy'] - b['citation_accuracy']) * 100:+.1f} pp | "
                f"{(m['answer_correctness'] - b['answer_correctness']) * 100:+.1f} pp |"
            )
        section_no += 1

    lines += [
        "",
        f"## {section_no}. 分类别指标",
        "",
        "| 模式 | 类别 | 题数 | Recall@4 | 引用准确率 | 回答正确率 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for run in runs:
        for category, data in run["by_category"].items():
            lines.append(
                f"| {run['mode']} | {category} | {data['n']} | {pct(data['recall_at_k'])} | "
                f"{pct(data['citation_accuracy'])} | {pct(data['answer_correctness'])} |"
            )

    lines += ["", f"## {section_no + 1}. 失败样例（每模式最多 12 条）", ""]
    for run in runs:
        failures = [
            d for d in run["details"]
            if not (d["recall_hit"] and d["citation_hit"] and d["answer_ok"])
        ]
        lines.append(f"### {run['mode']}（失败 {len(failures)} 条）")
        lines.append("")
        if not failures:
            lines.append("- 无")
            lines.append("")
            continue
        lines += [
            "| ID | 问题 | 首次命中排名 | Top1 命中 | 缺失关键词 |",
            "| --- | --- | --- | --- | --- |",
        ]
        for d in failures[:12]:
            top1 = d["top_hits"][0] if d["top_hits"] else None
            top1_text = f"{top1['source']} / {top1['section']}" if top1 else "-"
            rank = d["first_relevant_rank"] if d["first_relevant_rank"] else "未召回"
            missing = ",".join(d.get("missing_keywords") or []) or "-"
            lines.append(f"| {d['id']} | {d['question']} | {rank} | {top1_text} | {missing} |")
        lines.append("")

    lines += [
        f"## {section_no + 2}. 说明",
        "",
        "- 同一份知识库、同一套分块、同一个 Top-K，仅改变检索模式，构成单变量消融。",
        "- 向量检索余弦距离阈值 `RAG_SCORE_THRESHOLD` 以上的片段会被丢弃；向量路请求失败或"
        "结果为空时会自动降级为关键词检索，降级题数统计命中结果 mode 与请求模式不一致的题。",
        "- 回答正确率是关键词代理指标（Top-3 片段覆盖标注关键事实），不等价于语义完全正确。",
        "- 留出集由作者独立编写且与开发集无重复问句，但仍存在作者偏差，结论需谨慎外推。",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="图书馆 AI 检索消融实验（关键词/向量/混合）")
    parser.add_argument("--dataset", choices=["heldout", "dev"], default="heldout")
    parser.add_argument(
        "--modes",
        default="keyword,vector,hybrid",
        help="逗号分隔的检索模式，可选 keyword,vector,hybrid",
    )
    parser.add_argument("--top-k", type=int, default=4)
    parser.add_argument(
        "--rebuild-index",
        action="store_true",
        help="强制重建向量索引（知识库更新后使用）",
    )
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--json", type=Path, default=None)
    args = parser.parse_args()

    if args.top_k < 1:
        raise SystemExit("--top-k 必须大于 0")
    requested_modes: List[str] = []
    for raw in args.modes.split(","):
        mode = raw.strip().lower()
        if not mode:
            continue
        if mode not in ALL_MODES:
            raise SystemExit(f"不支持的检索模式: {mode}（可选 {', '.join(ALL_MODES)}）")
        if mode not in requested_modes:
            requested_modes.append(mode)
    if not requested_modes:
        raise SystemExit("--modes 不能为空")

    if args.dataset == "heldout":
        data_dir = EVAL_DIR / "heldout"
        default_out = EVAL_DIR / "ablation_retrieval.md"
        default_json = EVAL_DIR / "ablation_retrieval.json"
    else:
        data_dir = EVAL_DIR
        default_out = EVAL_DIR / "ablation_retrieval_dev.md"
        default_json = EVAL_DIR / "ablation_retrieval_dev.json"
    out_path = args.out or default_out
    json_path = args.json or default_json

    settings = get_settings()
    qa_items = load_jsonl(data_dir / "qa_set.jsonl")

    # 1) 检查哪些模式可跑
    skipped: Dict[str, str] = {}
    runnable: List[str] = []
    vector_reason = _check_vector_ready(settings) if any(
        m in {"vector", "hybrid"} for m in requested_modes
    ) else None
    for mode in requested_modes:
        if mode == "keyword":
            runnable.append(mode)
        elif vector_reason:
            skipped[mode] = vector_reason
        else:
            runnable.append(mode)

    # 2) 需要向量路时准备索引
    if any(m in {"vector", "hybrid"} for m in runnable):
        index_error = _prepare_index(settings, args.rebuild_index)
        if index_error:
            for mode in [m for m in runnable if m in {"vector", "hybrid"}]:
                skipped[mode] = index_error
            runnable = [m for m in runnable if m == "keyword"]

    # 3) 逐模式评测
    runs: List[Dict[str, Any]] = []
    for mode in runnable:
        print(f"[eval] {args.dataset} / {mode} ...")
        result = eval_qa(qa_items, args.top_k, mode=mode)
        metrics = result["metrics"]
        details = result["details"]
        ci = {
            "recall_at_1": metric_ci(details, "recall_at_1"),
            "recall_at_3": metric_ci(details, "recall_at_3"),
            "recall_at_k": metric_ci(details, "recall_at_k"),
            "mrr": metric_ci(details, "mrr"),
            "citation_accuracy": metric_ci(details, "citation_accuracy"),
            "answer_correctness": metric_ci(details, "answer_correctness"),
        }
        effective = _effective_check(details, mode)
        run = {
            "mode": mode,
            "metrics": metrics,
            "ci": ci,
            "by_category": result["by_category"],
            "details": details,
            **effective,
        }
        runs.append(run)
        print(
            f"  Recall@{args.top_k} {pct(metrics['recall_at_k'])} | MRR {metrics['mrr']:.3f} | "
            f"引用 {pct(metrics['citation_accuracy'])} | 回答 {pct(metrics['answer_correctness'])} | "
            f"降级 {effective['fallback_queries']}"
        )

    try:
        chunks = load_chunks(settings)
        chunk_count = len(chunks)
    except Exception:  # noqa: BLE001
        chunk_count = 0

    report: Dict[str, Any] = {
        "meta": {
            "generated_at": datetime.now(timeutil.TZ).strftime("%Y-%m-%d %H:%M:%S"),
            "dataset": args.dataset,
            "data_file": str(data_dir / "qa_set.jsonl"),
            "n": len(qa_items),
            "top_k": args.top_k,
            "embedding_configured": settings.embedding_configured,
            "embedding_model": settings.embedding_model if settings.embedding_configured else "",
            "rag_score_threshold": settings.rag_score_threshold,
            "rag_keyword_min_score": settings.rag_keyword_min_score,
            "chroma_collection": settings.chroma_collection,
            "documents": len(load_docs_count(settings)),
            "chunks": chunk_count,
            "vector_chunks": collection_count(settings) if settings.embedding_configured else 0,
            "modes_requested": requested_modes,
            "modes_run": runnable,
        },
        "skipped": skipped,
        "runs": runs,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render_markdown(report), encoding="utf-8")
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    if skipped:
        print("跳过模式：")
        for mode, reason in skipped.items():
            print(f"  - {mode}: {reason}")
    print(f"报告: {out_path}")
    print(f"明细: {json_path}")


def load_docs_count(settings) -> List[Any]:
    try:
        from app.rag.loader import load_documents

        return load_documents(settings.knowledge_dir)
    except Exception:  # noqa: BLE001
        return []


if __name__ == "__main__":
    main()
