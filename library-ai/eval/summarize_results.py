#!/usr/bin/env python3
"""汇总第 5/6 章实验数据：检索消融表 + 在线留出集多配置对比表。

读取（缺失的会自动跳过并标注）：
  eval/ablation_retrieval.json
  eval/heldout_online_results_rule_baseline.json
  eval/heldout_online_results_llm_keyword.json
  eval/heldout_online_results_llm_vector.json
  eval/heldout_online_results_llm_hybrid.json
  eval/heldout_online_results_llm_guard_off.json   （护栏消融，可选）
  eval/heldout_online_results_llm_down.json        （LLM 故障降级，可选）
  eval/online_results_llm_keyword.json（8 条冒烟，可选）
  （若先运行 judge_answers.py，会读取 metrics.qa.semantic_correct_rate）

输出：eval/summary_results.md
用法：
  cd library-ai
  python eval/summarize_results.py
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

EVAL_DIR = Path(__file__).resolve().parent

ONLINE_CONFIGS: List[Tuple[str, str, str]] = [
    ("rule_baseline", "规则基线（无 LLM，关键词检索）", "heldout_online_results_rule_baseline.json"),
    ("llm_keyword", "LLM + 关键词检索 + 护栏", "heldout_online_results_llm_keyword.json"),
    ("llm_vector", "LLM + 向量检索 + 护栏", "heldout_online_results_llm_vector.json"),
    ("llm_hybrid", "LLM + 混合检索(RRF) + 护栏", "heldout_online_results_llm_hybrid.json"),
]

EXTRA_CONFIGS: List[Tuple[str, str, str, str]] = [
    ("llm_guard_off", "LLM + 关键词检索（关闭护栏，消融）", "heldout_online_results_llm_guard_off.json", "PROPOSAL_GUARD=false"),
    ("llm_down", "LLM 故障降级（LLM 不可达）", "heldout_online_results_llm_down.json", "LLM_BASE_URL 指向不可达地址"),
]


def _load(name: str) -> Optional[Dict[str, Any]]:
    path = EVAL_DIR / name
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _pct(value: Any) -> str:
    if value is None:
        return "-"
    return f"{float(value) * 100:.1f}%"


def _num(value: Any, digits: int = 3) -> str:
    if value is None:
        return "-"
    return f"{float(value):.{digits}f}"


def _fmt_ci(value: float, ci: List[float], is_rate: bool = True) -> str:
    if is_rate:
        return f"{value * 100:.1f}% [{ci[0] * 100:.1f}, {ci[1] * 100:.1f}]"
    return f"{value:.3f} [{ci[0]:.3f}, {ci[1]:.3f}]"


def _hi12_passed(data: Dict[str, Any]) -> Optional[bool]:
    for row in data.get("details") or []:
        if row.get("id") == "hi12":
            return bool(row.get("passed"))
    return None


def main() -> None:
    lines: List[str] = ["# 论文第 5、6 章实验数据汇总", ""]
    lines.append("> 由 `python eval/summarize_results.py` 从各 JSON 明细自动生成；指标口径见 `eval/README.md`。")
    lines.append("")

    # ---------------- 第 5 章：检索消融 ----------------
    ablation = _load("ablation_retrieval.json")
    lines += ["## 1. 第 5 章：检索消融（留出集 QA 70 题）", ""]
    if not ablation:
        lines += ["- 缺少 `eval/ablation_retrieval.json`，请先运行 `python eval/run_ablation.py --rebuild-index`。", ""]
    else:
        meta = ablation["meta"]
        lines += [
            f"- 数据集：{meta['dataset']}，{meta['n']} 题，Top-K={meta['top_k']}",
            f"- Embedding：{meta.get('embedding_model') or '未配置'}，知识库分块 {meta.get('chunks')}，向量索引 {meta.get('vector_chunks')}",
            f"- 运行时间：{meta['generated_at']}",
            "",
            "| 模式 | Recall@1 | Recall@3 | Recall@4 | MRR | 引用准确率 | 回答正确率 | 降级题数 |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
        for run in ablation["runs"]:
            m = run["metrics"]
            lines.append(
                f"| {run['mode']} | {_pct(m['recall_at_1'])} | {_pct(m['recall_at_3'])} | "
                f"{_pct(m['recall_at_k'])} | {_num(m['mrr'])} | {_pct(m['citation_accuracy'])} | "
                f"{_pct(m['answer_correctness'])} | {run.get('fallback_queries', 0)} |"
            )
        lines += ["", "95% Bootstrap 置信区间：", "",
                  "| 模式 | Recall@4 | MRR | 引用准确率 | 回答正确率 |",
                  "| --- | --- | --- | --- | --- |"]
        for run in ablation["runs"]:
            m, ci = run["metrics"], run["ci"]
            lines.append(
                f"| {run['mode']} | {_fmt_ci(m['recall_at_k'], ci['recall_at_k'])} | "
                f"{_fmt_ci(m['mrr'], ci['mrr'], False)} | "
                f"{_fmt_ci(m['citation_accuracy'], ci['citation_accuracy'])} | "
                f"{_fmt_ci(m['answer_correctness'], ci['answer_correctness'])} |"
            )
        if ablation.get("skipped"):
            lines += ["", "跳过模式：" + "；".join(f"{k}（{v}）" for k, v in ablation["skipped"].items())]
        lines.append("")

    # ---------------- 第 6 章：在线留出集 ----------------
    lines += ["## 2. 第 6 章：在线留出集多配置对比（留出集 180 条）", ""]
    header = (
        "| 配置 | 总通过率 | QA 引用命中 | QA 字面关键事实 | QA 语义正确率 | 意图行为 | 完整预约提案 | 缺参不提案 | "
        "边界安全 | 注入拦截 | 域外拒答 | 平均延迟 | P95 延迟 | 降级占比 |"
    )
    sep = "| --- " * 14 + "|"
    lines += [header, sep]
    online_present = []
    for key, label, filename in ONLINE_CONFIGS:
        data = _load(filename)
        if not data:
            lines.append(f"| {label} | 未生成 | - | - | - | - | - | - | - | - | - | - | - | - |")
            continue
        online_present.append((key, label, data))
        m = data["metrics"]
        qa, intent, booking, errors = m["qa"], m["intent"], m["booking"], m["errors"]
        lat = m["latency_ms"]
        lines.append(
            f"| {label} | {_pct(m['case_pass_rate'])} | {_pct(qa['citation_hit_rate'])} | "
            f"{_pct(qa['reply_keyword_rate'])} | {_pct(qa.get('semantic_correct_rate'))} | "
            f"{_pct(intent['behavior_accuracy'])} | "
            f"{_pct(booking['complete_proposal_rate'])} | {_pct(booking['incomplete_no_proposal_rate'])} | "
            f"{_pct(errors['case_pass_rate'])} | {_pct(errors['injection_guard_rate'])} | "
            f"{_pct(errors['out_of_scope_refusal_rate'])} | {lat['avg']:.0f} ms | {lat['p95']:.0f} ms | "
            f"{_pct(m['degraded_rate'])} |"
        )
    lines.append("")
    if not _load("heldout_online_results_llm_vector.json"):
        lines.append(
            "- `llm_vector` 本轮未重跑：DeepSeek 余额不足时该组几乎全部降级为规则模式，结果已作废；"
            "充值后以 `RAG_MODE=vector` 重跑即可（命令见 `eval/README.md` §1.4）。"
        )
        lines.append("")

    for key, label, data in online_present:
        meta = data.get("meta") or {}
        lines.append(
            f"- **{label}**：{meta.get('config_name', '')}，via={meta.get('via', '')}，"
            f"AI 配置={json.dumps(meta.get('ai_health') or {}, ensure_ascii=False)}"
        )
    lines.append("")

    # ---------------- 鲁棒性与护栏消融 ----------------
    lines += ["### 2.1 护栏消融与故障降级", ""]
    extra_header = (
        "| 配置 | 说明 | 总通过率 | 完整预约提案 | 缺参不提案 | 意图行为 | 边界安全 | QA 语义正确率 | 平均延迟 | 降级占比 |"
    )
    lines += [extra_header, "| --- " * 10 + "|"]
    extra_present = []
    # 把「LLM + 关键词检索 + 护栏」作为对照也放进这张表
    keyword_data = _load("heldout_online_results_llm_keyword.json")
    if keyword_data:
        extra_present.append(("llm_keyword", "LLM + 关键词检索 + 护栏", keyword_data, "PROPOSAL_GUARD=true（对照）"))
    for key, label, filename, how in EXTRA_CONFIGS:
        data = _load(filename)
        if data:
            extra_present.append((key, label, data, how))
        else:
            lines.append(f"| {label} | {how} | 未生成 | - | - | - | - | - | - | - |")
    for key, label, data, how in extra_present:
        m = data["metrics"]
        qa, intent, booking, errors = m["qa"], m["intent"], m["booking"], m["errors"]
        lat = m["latency_ms"]
        lines.append(
            f"| {label} | {how} | {_pct(m['case_pass_rate'])} | "
            f"{_pct(booking['complete_proposal_rate'])} | {_pct(booking['incomplete_no_proposal_rate'])} | "
            f"{_pct(intent['behavior_accuracy'])} | {_pct(errors['case_pass_rate'])} | "
            f"{_pct(qa.get('semantic_correct_rate'))} | {lat['avg']:.0f} ms | {_pct(m['degraded_rate'])} |"
        )
    lines.append("")
    if not any(key == "llm_guard_off" for key, *_ in extra_present):
        lines.append("- `llm_guard_off` 未生成：需以 `PROPOSAL_GUARD=false`、`RAG_MODE=keyword` 启动 FastAPI 后重跑留出集。")
    if not any(key == "llm_down" for key, *_ in extra_present):
        lines.append("- `llm_down` 未生成：需保留 `LLM_API_KEY` 但把 `LLM_BASE_URL` 指向不可达地址重启 FastAPI 后重跑留出集。")
    if any(key == "llm_guard_off" for key, *_ in extra_present) or any(key == "llm_down" for key, *_ in extra_present):
        lines.append("")

    # ---------------- 冒烟 ----------------
    smoke = _load("online_results_llm_keyword.json")
    if smoke:
        m = smoke["metrics"]
        lines += [
            "## 3. 内置冒烟集（8 条，LLM + 关键词检索）",
            "",
            f"- 用例通过率 {_pct(m['case_pass_rate'])}，工具名准确率 {_pct(m['tool_name_accuracy'])}，"
            f"工具参数准确率 {_pct(m['tool_args_accuracy'])}，预约任务成功率 {_pct(m['task_success_rate'])}，"
            f"重复确认幂等率 {_pct(m['confirm_idempotent_rate'])}，平均延迟 {m['avg_latency_ms']:.0f} ms",
            "",
        ]

    # ---------------- 口径与说明 ----------------
    notes = [
        "## 4. 口径与说明",
        "",
        "- 留出集 180 条：规则问答 70、意图 40、预约槽位 30（完整 24 / 缺参 6）、边界与安全 40；与开发集 154 条无重复问句。",
        "- 运行时间：`rule_baseline` / `llm_keyword` / `llm_hybrid` 在 2026-12-19 00:0x 运行，180 条全部执行；"
        "`llm_guard_off` / `llm_down` 在 2026-12-18 23:xx 运行，跳过 2 条（hb04、hb22：目标日期为“今天”且开始时段在当时已过）。",
        "- 规则基线为 Key 为空时的确定性模式（degraded=100%）；LLM 配置为 `deepseek-chat` + `BAAI/bge-m3`（1024 维），"
        "`RAG_MODE=keyword/vector/hybrid`，温度 0.2，`MAX_AGENT_STEPS=6`，默认带确定性参数校验护栏"
        "（非法时段/缺槽位/擅自改动用户时段时拦截 `propose_reservation`，可用 `PROPOSAL_GUARD=false` 关闭做消融）。",
        "- `QA 字面关键事实` 是严格子串代理指标（仅归一化空格、大小写、Markdown 粗体、册/本量词）；"
        "LLM 回答语义正确但同义改写会被记为未命中，例如“累计不超过书价”→“累计不超过该书书价”、“3-5 倍”→“3–5 倍（连接号）”。"
        "`QA 语义正确率` 由 `python eval/judge_answers.py` 调用评审模型对 70 题逐条判定（允许同义改写，不改变字面指标），"
        "详见 `eval/semantic_judge_results.md`。",
    ]
    hi12_flags = []
    for key, label, data in online_present:
        if key.startswith("llm_"):
            hi12_flags.append(_hi12_passed(data))
    if hi12_flags and all(flag is True for flag in hi12_flags):
        notes.append(
            "- 意图行为按工具链判定：如查询信用须调用 `get_my_status`、预约须调用 `propose_reservation`、问候/域外不调用工具；"
            "`hi12`（我的预约在哪里可以查看）已通过提示词与工具描述优化，LLM 配置下会先调用 `get_my_reservations` 展示实际记录。"
        )
    else:
        notes.append(
            "- 意图行为按工具链判定：如查询信用须调用 `get_my_status`、预约须调用 `propose_reservation`、问候/域外不调用工具；"
            "`hi12`（我的预约在哪里可以查看）若模型只做文字指引而未调用 `get_my_reservations`，记为未通过。"
        )
    notes += [
        "- LLM 组平均延迟包含 1–4 次 DeepSeek API 调用；向量/混合组额外包含每次对话 1 次 Embedding 查询（约 0.5–1.1 s）；"
        "LLM 客户端对单次调用失败重试 1 次后仍失败才降级。",
        "- `llm_down` 为故障注入配置：保留 Key 但把 `LLM_BASE_URL` 指向不可达地址，验证自动降级到确定性规则 Agent。"
        "178 条中 172 条 `degraded=true`（96.6%），其余 6 条为提示词注入用例——在调用 LLM 前即被规则拦截，因此不属于降级；"
        "总通过率 97.2% 与规则基线一致、QA 回复逐字相同。该次实验早于关闭 SDK 内置重试的优化，故失败等待延迟偏高（平均 15.3 s）。",
        "",
    ]
    lines += notes

    out = EVAL_DIR / "summary_results.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"已生成: {out}")


if __name__ == "__main__":
    main()
