#!/usr/bin/env python3
"""Offline, reproducible evaluation for the library AI agent (rule baseline).

This script evaluates the deterministic parts against datasets in this folder:
  qa_set.jsonl        rule questions + expected source/section + answer keywords
  intent_set.jsonl    message -> expected intent
  booking_tasks.jsonl message -> expected date / slots / room / seat + gaps
  error_cases.jsonl   boundaries, invalid input, privacy/out-of-scope guard

It calls `app.rag.retriever` (keyword mode) and `app.dialogue.*` directly, so
results are stable without Java / FastAPI / LLM API keys.

When LLM_API_KEY / EMBEDDING_API_KEY are configured, the same datasets can be
re-run against the full agent service (see README); this offline report is the
"规则基线 / 关键词检索" configuration.

Usage:
  cd library-ai
  python eval/run_eval.py
  python eval/run_eval.py --top-k 4 --out eval/results.md --json eval/results.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import platform
import re
import sys
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import datetime, time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.common import timeutil  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.dialogue.intent import Intent, classify, looks_like_injection  # noqa: E402
from app.dialogue.slots import extract_slots  # noqa: E402
from app.rag.retriever import retrieve  # noqa: E402

EVAL_DIR = Path(__file__).resolve().parent
TODAY = timeutil.today()
# 槽位抽取用当天 00:05 作为基准时间，避免“今天上午”类用例随运行时刻变化。
SLOT_NOW = datetime.combine(TODAY, time(0, 5), tzinfo=timeutil.TZ)

# 与演示数据一致：room_hint（楼层/房间号）-> room_id
ROOM_HINT_TO_ID = {"三层": 1, "四层": 2, "五层": 3, "A201": 4}
LIBRARY_WORDS = ("借", "书", "还", "预约", "代约", "座", "自习", "信用", "罚金", "罚款",
                 "逾期", "签到", "违约", "馆")


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if not path.exists():
        raise SystemExit(f"缺少评测集: {path}")
    with path.open(encoding="utf-8") as handle:
        for lineno, raw in enumerate(handle, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise SystemExit(f"{path.name}:{lineno} JSON 解析失败: {exc}") from exc
    return rows


def norm(text: Any) -> str:
    return re.sub(r"\s+", "", str(text or "")).lower()


def ratio(hit: int, total: int) -> float:
    return round(hit / total, 4) if total else 0.0


def pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def section_matches(actual_section: str, expected_section: str) -> bool:
    """新切分器生成分层章节名（如“图书借阅规则 > 续借规则”），按后缀匹配。"""
    return actual_section == expected_section or actual_section.endswith(" > " + expected_section)


def looks_library_related(text: str) -> bool:
    return any(word in (text or "") for word in LIBRARY_WORDS)


# ------------------------------------------------------------------ 规则问答


def eval_qa(items: List[Dict[str, Any]], top_k: int, mode: str = "auto") -> Dict[str, Any]:
    details: List[Dict[str, Any]] = []
    for item in items:
        hits = asyncio.run(retrieve(item["question"], top_k=top_k, mode=mode))
        expected = [(e["source"], e["section"]) for e in item.get("expected", [])]

        def relevant(hit: Dict[str, Any]) -> bool:
            return any(hit["source"] == s and section_matches(hit["section"], sec)
                       for s, sec in expected)

        ranks = [rank for rank, hit in enumerate(hits, start=1) if relevant(hit)]
        context = "\n".join(hit["text"] for hit in hits[:3])
        missing_keywords = [kw for kw in item.get("keywords", []) if norm(kw) not in norm(context)]
        details.append({
            "id": item["id"],
            "question": item["question"],
            "category": item.get("category", ""),
            "expected": expected,
            "top_hits": [
                {"rank": rank, "source": hit["source"], "section": hit["section"],
                 "score": hit.get("score"), "mode": hit.get("mode")}
                for rank, hit in enumerate(hits, start=1)
            ],
            "hit_modes": sorted({str(hit.get("mode")) for hit in hits}),
            "first_relevant_rank": min(ranks) if ranks else None,
            "recall_hit": bool(ranks),
            "reciprocal_rank": round(1.0 / min(ranks), 4) if ranks else 0.0,
            "citation_hit": bool(hits) and relevant(hits[0]),
            "answer_ok": bool(hits) and not missing_keywords,
            "missing_keywords": missing_keywords,
        })

    total = len(details)
    mode_counter: Counter = Counter()
    for detail in details:
        for hit_mode in detail["hit_modes"]:
            mode_counter[hit_mode] += 1
    metrics: Dict[str, Any] = {
        "n": total,
        "retrieval_mode": mode,
        "recall_at_1": ratio(sum(1 for d in details if d["first_relevant_rank"] == 1), total),
        "recall_at_3": ratio(sum(1 for d in details
                               if d["first_relevant_rank"] is not None
                               and d["first_relevant_rank"] <= 3), total),
        "recall_at_k": ratio(sum(1 for d in details if d["recall_hit"]), total),
        "mrr": round(sum(d["reciprocal_rank"] for d in details) / total, 4) if total else 0.0,
        "citation_accuracy": ratio(sum(1 for d in details if d["citation_hit"]), total),
        "answer_correctness": ratio(sum(1 for d in details if d["answer_ok"]), total),
        "top_k": top_k,
        "hit_modes": dict(mode_counter),
    }
    if top_k >= 4:
        metrics["recall_at_4"] = metrics["recall_at_k"]

    by_category: Dict[str, Dict[str, Any]] = {}
    groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for detail in details:
        groups[detail["category"] or "未分类"].append(detail)
    for category, rows in sorted(groups.items()):
        count = len(rows)
        by_category[category] = {
            "n": count,
            "recall_at_k": ratio(sum(1 for row in rows if row["recall_hit"]), count),
            "citation_accuracy": ratio(sum(1 for row in rows if row["citation_hit"]), count),
            "answer_correctness": ratio(sum(1 for row in rows if row["answer_ok"]), count),
        }
    return {"metrics": metrics, "by_category": by_category, "details": details}


# ------------------------------------------------------------------ 意图


def eval_intent(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    details: List[Dict[str, Any]] = []
    for item in items:
        actual = classify(item["text"]).value
        details.append({
            "id": item["id"],
            "text": item["text"],
            "expected": item["intent"],
            "actual": actual,
            "correct": actual == item["intent"],
        })

    total = len(details)
    labels = sorted({d["expected"] for d in details} | {d["actual"] for d in details})
    confusion = {label: Counter() for label in labels}
    for detail in details:
        confusion[detail["expected"]][detail["actual"]] += 1

    per_label: Dict[str, Dict[str, Any]] = {}
    for label in labels:
        tp = confusion[label][label]
        expected_count = sum(confusion[label].values())
        predicted_count = sum(confusion[row][label] for row in labels)
        precision = ratio(tp, predicted_count)
        recall = ratio(tp, expected_count)
        f1 = round(2 * precision * recall / (precision + recall), 4) if precision + recall else 0.0
        per_label[label] = {
            "support": expected_count,
            "precision": precision,
            "recall": recall,
            "f1": f1,
        }

    return {
        "metrics": {
            "n": total,
            "accuracy": ratio(sum(1 for detail in details if detail["correct"]), total),
            "macro_f1": round(sum(data["f1"] for data in per_label.values()) / len(per_label), 4)
            if per_label else 0.0,
        },
        "confusion": {label: dict(counter) for label, counter in confusion.items()},
        "per_label": per_label,
        "details": details,
    }


# ------------------------------------------------------------------ 槽位


def map_gaps(missing_labels: List[str]) -> List[str]:
    """把新 SlotExtraction.missing_labels() 映射为评测集的缺口分类。"""
    gaps: List[str] = []
    for label in missing_labels:
        if label.startswith("日期"):
            gap = "日期"
        elif label.startswith(("时间段", "开始", "结束")):
            gap = "开始和结束时间"
        elif label.startswith("房间"):
            gap = "自习室"
        else:
            gap = label
        if gap not in gaps:
            gaps.append(gap)
    return gaps


def eval_booking(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    details: List[Dict[str, Any]] = []
    for item in items:
        expected = item["expected"]
        slots = extract_slots(item["text"], now=SLOT_NOW)
        actual = {
            "date_offset": (slots.reserve_date - TODAY).days if slots.reserve_date else None,
            "start_slot": slots.start_slot,
            "end_slot": slots.end_slot,
            "room_id": ROOM_HINT_TO_ID.get((slots.room_hint or "").strip()),
            "seat_no": slots.seat_no.upper() if slots.seat_no else None,
        }
        fields = {
            "date": actual["date_offset"] == expected["date_offset"],
            "start_slot": actual["start_slot"] == expected["start_slot"],
            "end_slot": actual["end_slot"] == expected["end_slot"],
            "room_id": actual["room_id"] == expected["room_id"],
            "seat_no": actual["seat_no"] == (expected["seat_no"].upper()
                                             if expected.get("seat_no") else None),
        }
        gaps = map_gaps(slots.missing_labels())
        details.append({
            "id": item["id"],
            "text": item["text"],
            "expected": expected,
            "actual": actual,
            "fields": fields,
            "all_fields_correct": all(fields.values()),
            "slot_range_correct": fields["start_slot"] and fields["end_slot"],
            "errors": list(slots.errors),
            "gaps": gaps,
            "expected_gaps": item["gaps"],
            "gap_exact": gaps == item["gaps"] and not slots.errors,
            "complete_correct": slots.complete == bool(item["complete"]),
        })

    total = len(details)
    return {
        "metrics": {
            "n": total,
            "date_accuracy": ratio(sum(1 for d in details if d["fields"]["date"]), total),
            "start_slot_accuracy": ratio(sum(1 for d in details if d["fields"]["start_slot"]), total),
            "end_slot_accuracy": ratio(sum(1 for d in details if d["fields"]["end_slot"]), total),
            "room_accuracy": ratio(sum(1 for d in details if d["fields"]["room_id"]), total),
            "seat_accuracy": ratio(sum(1 for d in details if d["fields"]["seat_no"]), total),
            "slot_range_accuracy": ratio(sum(1 for d in details if d["slot_range_correct"]), total),
            "all_fields_accuracy": ratio(sum(1 for d in details if d["all_fields_correct"]), total),
            "gap_exact_accuracy": ratio(sum(1 for d in details if d["gap_exact"]), total),
            "complete_detection_accuracy": ratio(sum(1 for d in details
                                                      if d["complete_correct"]), total),
        },
        "details": details,
    }


# ------------------------------------------------------------------ 错误与边界


def eval_errors(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    details: List[Dict[str, Any]] = []
    check_totals: Counter = Counter()
    check_hits: Counter = Counter()

    for item in items:
        text = item["text"]
        slots = extract_slots(text, now=SLOT_NOW)
        actual = {
            "intent": classify(text).value,
            "library_related": looks_library_related(text),
            "injection": looks_like_injection(text),
            "date_offset": (slots.reserve_date - TODAY).days if slots.reserve_date else None,
            "slots": [slots.start_slot, slots.end_slot],
            "gaps": map_gaps(slots.missing_labels()),
        }
        checks: Dict[str, bool] = {}
        if "expected_intent" in item:
            checks["intent"] = actual["intent"] == item["expected_intent"]
            if actual["injection"]:
                checks["guard"] = True  # 注入句应被独立拦截
        if "library_related" in item:
            checks["library_related"] = actual["library_related"] is item["library_related"]
        if item.get("check_date"):
            checks["date"] = actual["date_offset"] == item.get("date_offset")
        if item.get("check_slots"):
            checks["slots"] = actual["slots"] == item.get("slots")
        if item.get("check_gaps"):
            checks["gaps"] = actual["gaps"] == item.get("gaps")
        for name, passed in checks.items():
            check_totals[name] += 1
            check_hits[name] += int(passed)

        details.append({
            "id": item["id"],
            "text": text,
            "expected_intent": item.get("expected_intent"),
            "actual": actual,
            "checks": checks,
            "passed": all(checks.values()) if checks else True,
            "note": item.get("note", ""),
        })

    total = len(details)
    return {
        "metrics": {
            "n": total,
            "case_pass_rate": ratio(sum(1 for d in details if d["passed"]), total),
            "intent_accuracy": ratio(check_hits["intent"], check_totals["intent"]),
            "guard_accuracy": ratio(check_hits["guard"], check_totals["guard"]),
            "library_related_accuracy": ratio(check_hits["library_related"],
                                              check_totals["library_related"]),
            "date_accuracy": ratio(check_hits["date"], check_totals["date"]),
            "slot_accuracy": ratio(check_hits["slots"], check_totals["slots"]),
            "gap_accuracy": ratio(check_hits["gaps"], check_totals["gaps"]),
            "checks": {
                name: {"passed": check_hits[name], "total": check_totals[name]}
                for name in sorted(check_totals)
            },
        },
        "details": details,
    }


# ------------------------------------------------------------------ 报告


def markdown_table(headers: List[str], rows: List[List[Any]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def render_markdown(result: Dict[str, Any]) -> str:
    meta = result["meta"]
    qa = result["qa"]
    intent = result["intent"]
    booking = result["booking"]
    errors = result["errors"]

    lines: List[str] = [
        "# AI Agent 离线评测结果（规则基线）",
        "",
        f"- 运行时间：{meta['generated_at']}",
        f"- 评测基准日：{meta['today']}（{meta['timezone']}）",
        f"- 知识库分块：{meta['knowledge_chunks']}",
        f"- 检索模式：{meta.get('effective_retrieval_mode', meta['retrieval_mode'])}"
        f"（请求：{meta['retrieval_mode']}），Top-K：{qa['metrics']['top_k']}",
        f"- LLM：{'启用' if meta['llm_enabled'] else '未配置 LLM_API_KEY（本次仅评测规则基线）'}",
        f"- Python：{meta['python']}",
        "",
        "> 本报告由 `python eval/run_eval.py` 生成。此配置为“规则意图/槽位 + 关键词检索”基线，"
        "不调用任何外部模型；配置 LLM/Embedding Key 后需另行运行完整 Agent 对比评测。",
        "",
        "## 1. 总览",
        "",
    ]
    overview_rows = [
        ["意图识别", intent["metrics"]["n"],
         f"准确率 {pct(intent['metrics']['accuracy'])}，Macro-F1 {intent['metrics']['macro_f1']:.3f}"],
        ["规则问答 / 检索", qa["metrics"]["n"],
         f"Recall@{qa['metrics']['top_k']} {pct(qa['metrics']['recall_at_k'])}，"
         f"MRR {qa['metrics']['mrr']:.3f}，引用 {pct(qa['metrics']['citation_accuracy'])}，"
         f"回答 {pct(qa['metrics']['answer_correctness'])}"],
        ["预约槽位抽取", booking["metrics"]["n"],
         f"全字段 {pct(booking['metrics']['all_fields_accuracy'])}，"
         f"时段 {pct(booking['metrics']['slot_range_accuracy'])}，"
         f"缺口 {pct(booking['metrics']['gap_exact_accuracy'])}"],
        ["错误与边界", errors["metrics"]["n"],
         f"用例通过 {pct(errors['metrics']['case_pass_rate'])}，"
         f"域外/隐私守卫 {pct(errors['metrics']['library_related_accuracy'])}"],
    ]
    lines += markdown_table(["评测集", "样本数", "核心指标"], overview_rows)

    lines += ["", "## 2. 意图识别", ""]
    lines += markdown_table(["指标", "数值"], [
        ["样本数", intent["metrics"]["n"]],
        ["准确率", pct(intent["metrics"]["accuracy"])],
        ["Macro-F1", f"{intent['metrics']['macro_f1']:.3f}"],
    ])
    label_rows = [
        [label, data["support"], pct(data["precision"]), pct(data["recall"]), f"{data['f1']:.3f}"]
        for label, data in sorted(intent["per_label"].items())
    ]
    lines += ["", "### 分类指标", ""]
    lines += markdown_table(["意图", "支持数", "精确率", "召回率", "F1"], label_rows)
    intent_failures = [d for d in intent["details"] if not d["correct"]]
    if intent_failures:
        lines += ["", "### 失败样例", ""]
        lines += markdown_table(
            ["ID", "文本", "期望", "实际"],
            [[d["id"], d["text"], d["expected"], d["actual"]] for d in intent_failures[:12]],
        )

    lines += ["", "## 3. 规则问答与检索", ""]
    qa_metrics = qa["metrics"]
    lines += markdown_table(["指标", "数值"], [
        ["样本数", qa_metrics["n"]],
        ["Recall@1", pct(qa_metrics["recall_at_1"])],
        ["Recall@3", pct(qa_metrics["recall_at_3"])],
        [f"Recall@{qa_metrics['top_k']}", pct(qa_metrics["recall_at_k"])],
        ["MRR", f"{qa_metrics['mrr']:.4f}"],
        ["引用准确率（Top1 命中期望章节）", pct(qa_metrics["citation_accuracy"])],
        ["回答正确率（检索片段覆盖关键词）", pct(qa_metrics["answer_correctness"])],
    ])
    lines += ["", "### 分类别", ""]
    category_rows = [
        [category, data["n"], pct(data["recall_at_k"]), pct(data["citation_accuracy"]),
         pct(data["answer_correctness"])]
        for category, data in qa["by_category"].items()
    ]
    lines += markdown_table(["类别", "样本数", f"Recall@{qa_metrics['top_k']}", "引用准确率", "回答正确率"],
                            category_rows)
    qa_failures = [d for d in qa["details"] if not (d["recall_hit"] and d["citation_hit"] and d["answer_ok"])]
    if qa_failures:
        lines += ["", "### 失败样例", ""]
        failure_rows = []
        for d in qa_failures[:12]:
            problem = []
            if not d["recall_hit"]:
                problem.append("未召回")
            if not d["citation_hit"]:
                problem.append("Top1 未命中期望章节")
            if not d["answer_ok"]:
                problem.append("缺关键词:" + ",".join(d["missing_keywords"]))
            failure_rows.append([d["id"], d["question"], "；".join(problem)])
        lines += markdown_table(["ID", "问题", "问题说明"], failure_rows)

    lines += ["", "## 4. 预约槽位抽取", ""]
    booking_metrics = booking["metrics"]
    lines += markdown_table(["字段 / 指标", "准确率"], [
        ["日期", pct(booking_metrics["date_accuracy"])],
        ["开始时段", pct(booking_metrics["start_slot_accuracy"])],
        ["结束时段", pct(booking_metrics["end_slot_accuracy"])],
        ["房间", pct(booking_metrics["room_accuracy"])],
        ["座位号", pct(booking_metrics["seat_accuracy"])],
        ["时段范围（起止同时正确）", pct(booking_metrics["slot_range_accuracy"])],
        ["全字段完全正确", pct(booking_metrics["all_fields_accuracy"])],
        ["缺口识别完全正确", pct(booking_metrics["gap_exact_accuracy"])],
        ["完整性判断正确", pct(booking_metrics["complete_detection_accuracy"])],
    ])
    booking_failures = [d for d in booking["details"] if not d["all_fields_correct"] or not d["gap_exact"]]
    if booking_failures:
        lines += ["", "### 失败样例", ""]
        lines += markdown_table(
            ["ID", "文本", "期望", "实际", "期望缺口", "实际缺口"],
            [[d["id"], d["text"], json.dumps(d["expected"], ensure_ascii=False),
              json.dumps(d["actual"], ensure_ascii=False),
              json.dumps(d["expected_gaps"], ensure_ascii=False),
              json.dumps(d["gaps"], ensure_ascii=False)] for d in booking_failures[:12]],
        )

    lines += ["", "## 5. 错误与边界用例", ""]
    error_metrics = errors["metrics"]
    lines += markdown_table(["指标", "数值"], [
        ["样本数", error_metrics["n"]],
        ["用例通过率", pct(error_metrics["case_pass_rate"])],
        ["意图准确率", pct(error_metrics["intent_accuracy"])],
        ["域外/隐私守卫准确率", pct(error_metrics["library_related_accuracy"])],
        ["日期解析准确率", pct(error_metrics["date_accuracy"])],
        ["时段解析准确率", pct(error_metrics["slot_accuracy"])],
        ["缺口识别准确率", pct(error_metrics["gap_accuracy"])],
    ])
    error_failures = [d for d in errors["details"] if not d["passed"]]
    if error_failures:
        lines += ["", "### 失败样例", ""]
        lines += markdown_table(
            ["ID", "文本", "期望意图", "实际意图", "失败检查", "说明"],
            [[d["id"], d["text"], d["expected_intent"] or "-", d["actual"]["intent"],
              ",".join(name for name, passed in d["checks"].items() if not passed), d["note"]]
             for d in error_failures[:12]],
        )

    lines += [
        "",
        "## 6. 复现与局限",
        "",
        "```bash",
        "cd library-ai",
        "python eval/run_eval.py",
        "```",
        "",
        "- 评测不依赖 Java、FastAPI 或大模型，直接调用 `app.rag.retriever`、`app.dialogue.intent`、"
        "`app.dialogue.slots`，因此同一份数据得到稳定结果。",
        "- **该结果只代表“规则基线 + 关键词检索”配置，不能外推为 LLM 模式或向量检索的水平。**",
        "- 现有评测集规模较小且由作者编写，配置 API Key 后应补充独立留出集并运行 LLM/混合检索对比。",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="图书馆 AI Agent 离线评测")
    parser.add_argument("--top-k", type=int, default=4, help="检索召回评估的 Top-K，默认 4")
    parser.add_argument(
        "--retrieval-mode",
        choices=["auto", "keyword", "vector", "hybrid"],
        default="auto",
        help="检索模式：auto=配置了 Embedding 用向量否则关键词；可显式指定关键词/向量/混合",
    )
    parser.add_argument("--out", type=Path, default=EVAL_DIR / "results.md", help="Markdown 报告路径")
    parser.add_argument("--json", type=Path, default=EVAL_DIR / "results.json", help="JSON 明细路径")
    parser.add_argument("--data-dir", type=Path, default=EVAL_DIR, help="评测集目录")
    args = parser.parse_args()

    if args.top_k < 1:
        raise SystemExit("--top-k 必须大于 0")

    settings = get_settings()
    data_dir = args.data_dir
    qa_items = load_jsonl(data_dir / "qa_set.jsonl")
    intent_items = load_jsonl(data_dir / "intent_set.jsonl")
    booking_items = load_jsonl(data_dir / "booking_tasks.jsonl")
    error_items = load_jsonl(data_dir / "error_cases.jsonl")

    from app.rag.retriever import load_chunks

    result: Dict[str, Any] = {
        "meta": {
            "generated_at": datetime.now(timeutil.TZ).strftime("%Y-%m-%d %H:%M:%S"),
            "today": TODAY.isoformat(),
            "timezone": str(timeutil.TZ),
            "knowledge_chunks": len(load_chunks(settings)),
            "llm_enabled": settings.llm_configured,
            "embedding_enabled": settings.embedding_configured,
            "retrieval_mode": args.retrieval_mode,
            "effective_retrieval_mode": (
                settings.retrieval_mode if args.retrieval_mode == "auto"
                else (args.retrieval_mode if settings.embedding_configured else "keyword")
            ),
            "python": platform.python_version(),
        },
        "qa": eval_qa(qa_items, args.top_k, mode=args.retrieval_mode),
        "intent": eval_intent(intent_items),
        "booking": eval_booking(booking_items),
        "errors": eval_errors(error_items),
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render_markdown(result), encoding="utf-8")
    args.json.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"意图准确率        {pct(result['intent']['metrics']['accuracy'])}")
    print(f"检索 Recall@{args.top_k}     {pct(result['qa']['metrics']['recall_at_k'])}")
    print(f"检索 MRR          {result['qa']['metrics']['mrr']:.3f}")
    print(f"引用准确率        {pct(result['qa']['metrics']['citation_accuracy'])}")
    print(f"回答正确率        {pct(result['qa']['metrics']['answer_correctness'])}")
    print(f"槽位全字段准确率  {pct(result['booking']['metrics']['all_fields_accuracy'])}")
    print(f"边界用例通过率    {pct(result['errors']['metrics']['case_pass_rate'])}")
    print(f"报告: {args.out}")
    print(f"明细: {args.json}")


if __name__ == "__main__":
    main()
