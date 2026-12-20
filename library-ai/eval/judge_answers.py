#!/usr/bin/env python3
"""QA 回答语义正确性评审（LLM-as-judge）。

背景：`run_online_eval.py` 的 `reply_keywords` 是严格字面子串指标——规则基线直接
输出规则原文，关键词天然命中；LLM 会做同义改写/加修饰词（如“累计不超过**该书**书价”、
“寒假**期间**……闭馆”），字面匹配会低估 LLM 的实际正确率。

本脚本对已生成的在线评测结果 JSON 中的 QA 用例（规则问答）做语义判分：
  - 输入：用户问题、必须覆盖的关键事实（qa_set.jsonl 的 keywords）、回复中引用的
    知识库片段、助手回复；
  - 评审模型（默认沿用 .env 的 LLM 配置，temperature=0）判断回复是否**在语义上**
    正确回答了问题并覆盖全部关键事实；允许同义改写、语序/标点/连接号/加粗差异、
    多出解释性文字，但关键事实缺失、答反或与引用规则矛盾判为错误；
  - 结果写回各结果 JSON 的 `details[i].semanticJudge`，并补充
    `metrics.qa.semantic_correct_rate`，同时生成 `eval/semantic_judge_results.md`；
  - 相同（模型, 题目 ID, 回复）会命中 `eval/semantic_judge_cache.json` 缓存，不重复计费。

用法：
  cd library-ai
  python eval/judge_answers.py                       # 评审 eval/heldout_online_results_*.json
  python eval/judge_answers.py --only llm_keyword,llm_vector
  python eval/judge_answers.py --workers 6
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from openai import OpenAI

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.config import get_settings  # noqa: E402

EVAL_DIR = Path(__file__).resolve().parent
CACHE_PATH = EVAL_DIR / "semantic_judge_cache.json"
OUT_MD = EVAL_DIR / "semantic_judge_results.md"

_SYSTEM_PROMPT = (
    "你是图书馆智能助手的评测员。你需要判断【助手回复】是否在语义上正确回答了【用户问题】，"
    "并完整覆盖【关键事实】。\n"
    "判定为正确（correct=true）的情况：回复表达了与关键事实相同的意思，包括同义改写、"
    "语序调整、增加修饰词或量词（如“该书书价”）、连接号/标点/加粗差异、分点与解释性补充。\n"
    "判定为错误（correct=false）的情况：遗漏任一关键事实、把事实答反、给出与馆规矛盾的结论，"
    "或答非所问。\n"
    "只输出一个严格的 JSON 对象，不要输出任何其他文字：\n"
    '{"correct": true 或 false, "missing": ["未覆盖的关键事实"], "reason": "一句话理由"}'
)


def _load_qa_cases(heldout_dir: Path) -> Dict[str, Dict[str, Any]]:
    cases: Dict[str, Dict[str, Any]] = {}
    path = heldout_dir / "qa_set.jsonl"
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            cases[str(item["id"])] = item
    return cases


def _parse_judge_json(text: str) -> Optional[Dict[str, Any]]:
    raw = (text or "").strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw, re.S)
        if not match:
            return None
        try:
            data = json.loads(match.group(0))
        except json.JSONDecodeError:
            return None
    if not isinstance(data, dict) or "correct" not in data:
        return None
    return data


def _build_user_prompt(case: Dict[str, Any], reply: str, citations: List[Dict[str, Any]]) -> str:
    keywords = case.get("keywords") or []
    snippets: List[str] = []
    for citation in citations[:3]:
        text = str(citation.get("snippet") or "").strip()
        if text:
            snippets.append(f"- {citation.get('source', '')} · {citation.get('section', '')}：{text[:360]}")
    context = "\n".join(snippets) if snippets else "（无引用片段）"
    return (
        f"【用户问题】{case.get('question', '')}\n"
        f"【关键事实】{'；'.join(str(k) for k in keywords)}\n"
        f"【引用到的馆规片段】\n{context}\n"
        f"【助手回复】\n{reply}\n"
        "请只输出 JSON。"
    )


def _cache_key(model: str, case_id: str, reply: str) -> str:
    digest = hashlib.sha1(reply.encode("utf-8")).hexdigest()[:16]
    return f"{model}|{case_id}|{digest}"


def judge_one(
    client: OpenAI,
    model: str,
    case: Dict[str, Any],
    detail: Dict[str, Any],
    cache: Dict[str, Any],
    lock: threading.Lock,
) -> Tuple[Dict[str, Any], bool]:
    """返回 (verdict, from_cache)。"""
    reply = str(detail.get("reply") or "")
    case_id = str(detail.get("id") or case.get("id"))
    key = _cache_key(model, case_id, reply)
    with lock:
        cached = cache.get(key)
    if isinstance(cached, dict) and "correct" in cached:
        return {**cached, "model": model}, True

    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": _build_user_prompt(case, reply, detail.get("citations") or [])},
    ]
    last_error = ""
    for attempt in range(2):
        try:
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=0,
                max_tokens=300,
            )
            content = response.choices[0].message.content if response.choices else ""
            parsed = _parse_judge_json(str(content or ""))
            if parsed is not None:
                verdict = {
                    "correct": bool(parsed.get("correct")),
                    "missing": [str(x) for x in (parsed.get("missing") or []) if str(x).strip()],
                    "reason": str(parsed.get("reason") or "")[:300],
                    "model": model,
                    "judged_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                }
                with lock:
                    cache[key] = verdict
                return verdict, False
            last_error = "评审输出不是合法 JSON"
        except Exception as exc:  # noqa: BLE001
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt == 0:
                time.sleep(0.5)
    return {
        "correct": None,
        "missing": [],
        "reason": f"评审调用失败：{last_error}"[:300],
        "model": model,
        "judged_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }, False


def _save_cache(cache: Dict[str, Any]) -> None:
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def _judge_file(
    path: Path,
    qa_cases: Dict[str, Dict[str, Any]],
    model: str,
    workers: int,
    cache: Dict[str, Any],
    lock: threading.Lock,
) -> Dict[str, Any]:
    report = json.loads(path.read_text(encoding="utf-8"))
    details = report.get("details") or []
    qa_rows = [
        row for row in details
        if row.get("task") == "qa_set" and not row.get("skipped") and str(row.get("id")) in qa_cases
    ]

    settings = get_settings()
    client = OpenAI(
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key,
        timeout=max(15.0, float(settings.llm_timeout_seconds)),
    )
    try:
        tasks = {}
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            for row in qa_rows:
                future = pool.submit(
                    judge_one, client, model, qa_cases[str(row["id"])], row, cache, lock
                )
                tasks[future] = row
            done = 0
            for future in as_completed(tasks):
                row = tasks[future]
                try:
                    verdict, from_cache = future.result()
                except Exception as exc:  # noqa: BLE001
                    verdict = {"correct": None, "missing": [], "reason": f"评审异常: {exc}"[:300], "model": model}
                    from_cache = False
                row["semanticJudge"] = verdict
                done += 1
                if done % 10 == 0 or done == len(tasks):
                    print(f"  {path.name}: {done}/{len(tasks)}")
    finally:
        try:
            client.close()
        except Exception:  # noqa: BLE001
            pass

    judged = [row for row in qa_rows if row.get("semanticJudge", {}).get("correct") is not None]
    correct = sum(1 for row in judged if row["semanticJudge"]["correct"])
    failed = [row for row in judged if not row["semanticJudge"]["correct"]]
    literal_fail = [row for row in judged if not row.get("checks", {}).get("reply_keywords")]
    literal_fail_but_semantic_ok = [row for row in literal_fail if row["semanticJudge"]["correct"]]
    literal_ok_but_semantic_fail = [
        row for row in judged
        if row.get("checks", {}).get("reply_keywords") and not row["semanticJudge"]["correct"]
    ]

    qa_metrics = report.setdefault("metrics", {}).setdefault("qa", {})
    qa_metrics["semantic_judged_n"] = len(judged)
    qa_metrics["semantic_correct_rate"] = round(correct / len(judged), 4) if judged else None
    qa_metrics["semantic_judge_model"] = model
    report.setdefault("meta", {})["semantic_judge"] = {
        "model": model,
        "judged_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "n_judged": len(judged),
        "n_failed": len(qa_rows) - len(judged),
    }
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "path": path,
        "config_name": (report.get("meta") or {}).get("config_name") or path.stem,
        "n": len(judged),
        "correct": correct,
        "rate": qa_metrics["semantic_correct_rate"],
        "literal_rate": qa_metrics.get("reply_keyword_rate"),
        "citation_rate": qa_metrics.get("citation_hit_rate"),
        "literal_fail_but_semantic_ok": literal_fail_but_semantic_ok,
        "literal_ok_but_semantic_fail": literal_ok_but_semantic_fail,
        "failed": failed,
    }


def _render_markdown(summaries: List[Dict[str, Any]], model: str) -> str:
    lines: List[str] = [
        "# QA 语义正确性评审（LLM-as-judge）",
        "",
        f"- 评审模型：`{model}`（temperature=0，固定 rubric；允许同义改写/语序/标点/加粗/连接号差异）",
        f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "- 评审对象：在线留出集规则问答 70 题；`字面关键事实` 为严格子串代理指标，`语义正确率` 为 LLM 评审结果。",
        "",
        "## 1. 汇总",
        "",
        "| 配置 | QA 题数 | 引用命中率 | 字面关键事实 | 语义正确率 | 字面失败但语义正确 | 字面命中但语义错误 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for item in summaries:
        def pct(value: Any) -> str:
            return "-" if value is None else f"{float(value) * 100:.1f}%"

        lines.append(
            f"| {item['config_name']} | {item['n']} | {pct(item['citation_rate'])} | "
            f"{pct(item['literal_rate'])} | {pct(item['rate'])} | "
            f"{len(item['literal_fail_but_semantic_ok'])} | {len(item['literal_ok_but_semantic_fail'])} |"
        )
    lines.append("")

    lines += [
        "## 2. 字面未命中但语义正确的样例",
        "",
        "| 配置 | ID | 问题 | 未命中的字面关键事实 | 评审理由 |",
        "| --- | --- | --- | --- | --- |",
    ]
    any_row = False
    for item in summaries:
        for row in item["literal_fail_but_semantic_ok"][:12]:
            any_row = True
            missing = "、".join(row.get("semanticJudge", {}).get("missing") or []) or "-"
            reason = (row.get("semanticJudge", {}).get("reason") or "").replace("|", "/")
            lines.append(
                f"| {item['config_name']} | {row.get('id')} | {row.get('message', '')} | {missing} | {reason} |"
            )
    if not any_row:
        lines.append("| - | - | - | - | - |")
    lines.append("")

    lines += [
        "## 3. 语义判定为错误的样例",
        "",
        "| 配置 | ID | 问题 | 缺失关键事实 | 评审理由 |",
        "| --- | --- | --- | --- | --- |",
    ]
    any_fail = False
    for item in summaries:
        for row in item["failed"][:20]:
            any_fail = True
            verdict = row.get("semanticJudge") or {}
            missing = "、".join(verdict.get("missing") or []) or "-"
            reason = (verdict.get("reason") or "").replace("|", "/")
            lines.append(f"| {item['config_name']} | {row.get('id')} | {row.get('message', '')} | {missing} | {reason} |")
    if not any_fail:
        lines.append("| - | - | - | - | - |")
    lines.append("")

    lines += [
        "## 4. 说明",
        "",
        "- 语义评判由大模型完成，存在评审偏差；建议对“语义判定为错误”的样例做人工复核。",
        "- 评审输入包含问题、关键事实、回复引用的馆规片段与回复正文；相同（模型, 题目, 回复）命中缓存，不重复调用。",
        "- 论文中建议同时报告：引用命中率（可验证来源）、字面关键事实命中率（严格代理指标）与语义正确率（评审指标）。",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="QA 回答语义正确性评审（LLM-as-judge）")
    parser.add_argument("--only", default="", help="只评审名称包含这些子串的文件（逗号分隔），默认全部")
    parser.add_argument("--model", default="", help="评审模型，默认使用 .env 的 LLM_MODEL")
    parser.add_argument("--workers", type=int, default=6, help="并发评审线程数")
    parser.add_argument("--heldout-dir", type=Path, default=EVAL_DIR / "heldout")
    args = parser.parse_args()

    settings = get_settings()
    if not settings.llm_configured:
        raise SystemExit("未配置 LLM_API_KEY / LLM_BASE_URL / LLM_MODEL，无法调用评审模型")
    model = args.model or settings.llm_model
    qa_cases = _load_qa_cases(args.heldout_dir)

    files = sorted(EVAL_DIR.glob("heldout_online_results_*.json"))
    if args.only:
        needles = [s.strip() for s in args.only.split(",") if s.strip()]
        files = [p for p in files if any(n in p.name for n in needles)]
    if not files:
        raise SystemExit("未找到待评审的 heldout_online_results_*.json")

    cache: Dict[str, Any] = {}
    if CACHE_PATH.exists():
        try:
            cache = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            cache = {}
    lock = threading.Lock()

    summaries: List[Dict[str, Any]] = []
    for path in files:
        print(f"[judge] {path.name}")
        summary = _judge_file(path, qa_cases, model, args.workers, cache, lock)
        summaries.append(summary)
        _save_cache(cache)
        print(
            f"  -> 语义正确率 {summary['rate']}（字面 {summary['literal_rate']}），"
            f"字面失败但语义正确 {len(summary['literal_fail_but_semantic_ok'])} 条，"
            f"语义错误 {len(summary['failed'])} 条"
        )

    OUT_MD.write_text(_render_markdown(summaries, model), encoding="utf-8")
    print(f"已生成: {OUT_MD}")


if __name__ == "__main__":
    main()
