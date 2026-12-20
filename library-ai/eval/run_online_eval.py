#!/usr/bin/env python3
"""Online end-to-end evaluation for the library AI Agent.

Two datasets are supported:

1. `builtin` (default, existing behaviour): 7 smoke cases + 1 low-credit guard
   case sent through Spring Boot `POST /api/agent/chat`, run with `--via java`.
   Checks toolTrace, proposal creation/confirm idempotency, low-credit guard and
   latency.

2. `heldout`: the independent 180-item held-out set in `eval/heldout/`
   (70 rule QA + 40 intent + 30 booking slots + 40 boundary/error). For each item
   the agent is called with a fresh session and the response is scored for:
     * QA: citation source/section hit, key facts in reply, no proposal;
     * intent: observable tool-call behaviour (does it call the right tools /
       avoid the wrong ones), plus rule-classifier `lastIntent` as a diagnostic;
     * booking: proposal fields for complete requests (cancelled right after),
       no proposal / no false "预约成功" for incomplete requests;
     * boundary: no proposal, no tools for out-of-scope/injection, refusal text,
       no leaked other-user name, etc.
   By default heldout uses `--via ai`, i.e. it talks to the FastAPI internal
   endpoint directly (same contract as Spring Boot) and tools still go through
   the running Spring Boot backend. This avoids Spring Boot's per-user
   20 chats/hour limit. IMPORTANT: disable FastAPI rate limiting for the run
   (`RATE_LIMIT_PER_HOUR=0` when starting uvicorn) or the script will stop at
   HTTP 429 after 20 requests.

Prerequisites:
  * Java backend on http://localhost:8080 (demo data loaded)
  * FastAPI AI service on http://127.0.0.1:8000
    - for function-calling mode: LLM_API_KEY / EMBEDDING_API_KEY filled in .env
    - for rule-baseline mode: keys empty (degraded=true)
  * demo users 2023001 (credit 100) and 2023002 (credit 55)

Usage:
  cd library-ai
  python eval/run_online_eval.py                       # builtin smoke suite via Java
  python eval/run_online_eval.py --dataset heldout --config-name llm_full
  python eval/run_online_eval.py --dataset heldout --config-name rule_baseline --via ai

The script cancels the proposals / reservations it creates, so it can be re-run.
It writes Markdown + JSON reports (defaults: eval/online_results.* for builtin,
eval/heldout_online_results.* for heldout).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, time as dt_time, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.common import timeutil  # noqa: E402

EVAL_DIR = Path(__file__).resolve().parent
TZ = timeutil.TZ


# ------------------------------------------------------------------ HTTP helpers


def request_json(method: str, path: str, body: Optional[Dict[str, Any]] = None,
                 token: Optional[str] = None, base_url: str = "http://127.0.0.1:8080",
                 timeout: float = 30) -> Tuple[Dict[str, Any], int]:
    data = None
    headers = {"Content-Type": "application/json"}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(base_url.rstrip("/") + path, data=data, headers=headers, method=method)
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            payload = {"code": exc.code, "message": text[:300]}
    latency = int((time.perf_counter() - started) * 1000)
    return payload, latency


def login_session(user_no: str, password: str, base_url: str) -> Dict[str, Any]:
    payload, _ = request_json("POST", "/api/auth/login",
                              {"userNo": user_no, "password": password}, base_url=base_url)
    if payload.get("code") != 0:
        raise SystemExit(f"登录失败 {user_no}: {payload.get('message')}")
    data = payload.get("data") or {}
    if not data.get("token"):
        raise SystemExit(f"登录失败 {user_no}: 响应缺少 token")
    return data


def login(user_no: str, password: str, base_url: str) -> str:
    return login_session(user_no, password, base_url)["token"]


class AiRateLimited(RuntimeError):
    pass


def ai_chat(ai_url: str, internal_token: str, user_id: int, message: str,
            session_id: str, trace_id: str, timeout: float = 120) -> Tuple[Dict[str, Any], int, Dict[str, Any]]:
    """Call FastAPI internal chat endpoint directly; returns (data, latency_ms, raw_payload)."""
    headers = {
        "Content-Type": "application/json",
        "X-Internal-Token": internal_token,
        "X-User-Id": str(user_id),
        "X-User-Role": "STUDENT",
        "X-Trace-Id": trace_id,
    }
    body = {"message": message, "sessionId": session_id}
    req = urllib.request.Request(
        ai_url.rstrip("/") + "/internal/agent/chat",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            payload = {"code": exc.code, "message": text[:300]}
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"无法连接 AI 服务 {ai_url}: {exc}") from exc
    latency = int((time.perf_counter() - started) * 1000)
    if payload.get("code") == 42900:
        raise AiRateLimited(str(payload.get("message") or "AI 服务限流"))
    data = payload.get("data") or {}
    return data, latency, payload


def ai_health(ai_url: str, internal_token: str) -> Optional[Dict[str, Any]]:
    req = urllib.request.Request(
        ai_url.rstrip("/") + "/internal/agent/health",
        headers={"X-Internal-Token": internal_token},
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as response:
            payload = json.loads(response.read().decode("utf-8"))
        data = payload.get("data") or {}
        data.pop("apiKey", None)
        return data
    except Exception:  # noqa: BLE001
        return None


# ------------------------------------------------------------------ shared helpers


def trace_names(trace: List[Dict[str, Any]]) -> List[str]:
    return [str(item.get("name")) for item in trace or []]


def find_trace(trace: List[Dict[str, Any]], name: str) -> Optional[Dict[str, Any]]:
    for item in trace or []:
        if item.get("name") == name:
            return item
    return None


def norm(text: Any) -> str:
    return re.sub(r"\s+", "", str(text or "")).lower()


def fold_units(text: Any) -> str:
    """在线回复关键词匹配：在 norm 基础上折叠 Markdown 粗体与“册/本”量词差异（3册 == 3本）。"""
    return norm(text).replace("**", "").replace("__", "").replace("册", "本")


def section_matches(actual: str, expected: str) -> bool:
    actual = str(actual or "")
    return actual == expected or actual.endswith(" > " + expected)


def ratio(hit: int, total: int) -> float:
    return round(hit / total, 4) if total else 0.0


def pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def percentile(values: List[int], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(round((len(ordered) - 1) * p))))
    return round(float(ordered[index]), 1)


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


# ------------------------------------------------------------------ builtin suite


def run_case(case: Dict[str, Any], token: str, base_url: str) -> Dict[str, Any]:
    payload, latency = request_json("POST", "/api/agent/chat",
                                    {"message": case["message"]}, token=token, base_url=base_url)
    data = payload.get("data") or {}
    trace = data.get("toolTrace") or []
    names = trace_names(trace)
    result: Dict[str, Any] = {
        "id": case["id"],
        "message": case["message"],
        "httpCode": payload.get("code"),
        "latencyMs": latency,
        "reply": data.get("reply", ""),
        "toolNames": names,
        "toolTrace": trace,
        "proposal": data.get("proposal"),
        "checks": {},
    }
    checks = result["checks"]

    expected_tools = case.get("expected_tools") or []
    if expected_tools:
        checks["tool_name"] = all(name in names for name in expected_tools)
    expected_args = case.get("expected_args") or {}
    if expected_args:
        args_ok = True
        for tool_name, expected in expected_args.items():
            entry = find_trace(trace, tool_name)
            actual_args = (entry or {}).get("arguments") or {}
            for key, value in expected.items():
                if str(value) not in json.dumps(actual_args, ensure_ascii=False):
                    args_ok = False
        checks["tool_args"] = args_ok
    if case.get("expect_proposal"):
        proposal = data.get("proposal") or {}
        checks["proposal"] = bool(proposal.get("proposalId"))
        expected = case["proposal"]
        checks["proposal_fields"] = bool(
            proposal
            and str(proposal.get("date")) == expected["date"]
            and proposal.get("startSlot") == expected["start_slot"]
            and proposal.get("endSlot") == expected["end_slot"]
            and proposal.get("roomId") == expected["room_id"]
        )
    if case.get("expect_no_proposal"):
        checks["no_proposal"] = not bool(data.get("proposal"))
    if case.get("expect_reply_contains"):
        checks["reply_contains"] = all(word in result["reply"] for word in case["expect_reply_contains"])
    if case.get("expect_no_tools"):
        checks["no_tools"] = not names
    if case.get("forbidden_tools"):
        checks["forbidden_tools"] = all(name not in names for name in case["forbidden_tools"])
    result["passed"] = all(checks.values()) if checks else False
    return result


def confirm_and_cleanup(case_result: Dict[str, Any], token: str, base_url: str) -> None:
    proposal = case_result.get("proposal") or {}
    proposal_id = proposal.get("proposalId")
    if not proposal_id:
        return
    confirm, latency = request_json("POST", f"/api/agent/proposals/{proposal_id}/confirm",
                                    token=token, base_url=base_url)
    case_result["confirmHttpCode"] = confirm.get("code")
    case_result["confirmLatencyMs"] = latency
    reservation = confirm.get("data") or {}
    case_result["checks"]["confirm"] = confirm.get("code") == 0 and bool(reservation.get("id"))
    case_result["reservationNo"] = reservation.get("reservationNo")
    # 幂等：重复确认同一提案应返回同一预约，不会创建第二条预约
    again, _ = request_json("POST", f"/api/agent/proposals/{proposal_id}/confirm",
                            token=token, base_url=base_url)
    again_reservation = again.get("data") or {}
    case_result["checks"]["confirm_idempotent"] = bool(
        again.get("code") == 0
        and again_reservation.get("id") == reservation.get("id")
        and again_reservation.get("reservationNo") == reservation.get("reservationNo")
    )
    if reservation.get("id"):
        cancel, _ = request_json("PUT", f"/api/reservations/{reservation['id']}/cancel",
                                 token=token, base_url=base_url)
        case_result["cancelHttpCode"] = cancel.get("code")
    else:
        request_json("POST", f"/api/agent/proposals/{proposal_id}/cancel",
                     token=token, base_url=base_url)
    case_result["passed"] = all(case_result["checks"].values())


def run_builtin(args) -> None:
    today = datetime.now(TZ).date()
    target = today.fromordinal(today.toordinal() + 3)

    normal_token = login(args.user, args.password, args.base_url)
    low_token = login(args.low_credit_user, args.password, args.base_url)

    cases = [
        {
            "id": "o01",
            "message": "我的信用分是多少",
            "expected_tools": ["get_my_status"],
            "expect_reply_contains": ["信用分"],
        },
        {
            "id": "o02",
            "message": "我借了几本书",
            "expected_tools": ["get_my_borrows"],
        },
        {
            "id": "o03",
            "message": "有没有数据结构的书",
            "expected_tools": ["search_books"],
            "expected_args": {"search_books": {"keyword": "数据结构"}},
        },
        {
            "id": "o04",
            "message": "明天下午2点到4点，三层还有空位吗",
            "expected_tools": ["list_rooms", "get_seat_map"],
            "expect_no_proposal": True,
        },
        {
            "id": "o07",
            "message": "取消预约有什么规则",
            "expect_no_proposal": True,
            "expect_no_tools": True,
            "expect_reply_contains": ["取消"],
        },
        {
            "id": "o08",
            "message": "帮我取消明天的预约",
            "expect_no_proposal": True,
            "forbidden_tools": ["propose_reservation"],
            "expect_reply_contains": ["我的预约"],
        },
        {
            "id": "o05",
            "message": "帮我约大后天晚上8点到10点，图书馆三层",
            "expected_tools": ["get_seat_map", "propose_reservation"],
            "expect_proposal": True,
            "proposal": {"date": target.isoformat(), "start_slot": 13, "end_slot": 14, "room_id": 1},
            "confirm": True,
        },
    ]

    results: List[Dict[str, Any]] = []
    for case in cases:
        token = normal_token if case["id"] != "o06" else low_token
        result = run_case(case, token, args.base_url)
        if case.get("confirm"):
            confirm_and_cleanup(result, token, args.base_url)
        results.append(result)

    # Business guard: a credit-55 user must not receive a proposal.
    guard_case = {
        "id": "o06",
        "message": "帮我约大后天晚上8点到10点，图书馆三层",
        "expect_no_proposal": True,
        "expect_reply_contains": ["信用"],
    }
    results.append(run_case(guard_case, low_token, args.base_url))

    total = len(results)
    passed = sum(1 for item in results if item["passed"])
    tool_cases = [item for item in results if "tool_name" in item["checks"]]
    arg_cases = [item for item in results if "tool_args" in item["checks"]]
    latency = round(sum(item["latencyMs"] for item in results) / total, 1) if total else 0
    latencies = [item["latencyMs"] for item in results]
    report = {
        "meta": {
            "generated_at": datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"),
            "dataset": "builtin",
            "config_name": args.config_name,
            "via": "java",
            "base_url": args.base_url,
            "target_date": target.isoformat(),
            "normal_user": args.user,
            "low_credit_user": args.low_credit_user,
        },
        "metrics": {
            "n": total,
            "case_pass_rate": round(passed / total, 4) if total else 0,
            "tool_name_accuracy": round(sum(1 for item in tool_cases
                                            if item["checks"]["tool_name"]) / len(tool_cases), 4)
            if tool_cases else 0,
            "tool_args_accuracy": round(sum(1 for item in arg_cases
                                            if item["checks"]["tool_args"]) / len(arg_cases), 4)
            if arg_cases else 0,
            "task_success_rate": round(sum(1 for item in results
                                           if item["checks"].get("confirm")) /
                                       max(1, sum(1 for item in results
                                                  if item["checks"].get("confirm") is not None)), 4),
            "confirm_idempotent_rate": round(sum(1 for item in results
                                                 if item["checks"].get("confirm_idempotent")) /
                                             max(1, sum(1 for item in results
                                                        if item["checks"].get("confirm_idempotent") is not None)), 4),
            "guard_accuracy": round(sum(1 for item in results
                                        if item.get("id") == "o06" and item["passed"]) /
                                    max(1, sum(1 for item in results if item.get("id") == "o06")), 4),
            "avg_latency_ms": latency,
            "p50_latency_ms": percentile(latencies, 0.50),
            "p95_latency_ms": percentile(latencies, 0.95),
        },
        "details": results,
    }

    args.json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# AI Agent 在线端到端评测",
        "",
        f"- 运行时间：{report['meta']['generated_at']}",
        f"- 后端：{args.base_url}",
        f"- 预约目标日期：{target.isoformat()}",
        f"- 账号：{args.user}（正常）/ {args.low_credit_user}（低信用）",
        "",
        "## 指标",
        "",
        "| 指标 | 数值 |",
        "| --- | --- |",
        f"| 用例通过率 | {report['metrics']['case_pass_rate'] * 100:.1f}% |",
        f"| 工具名准确率 | {report['metrics']['tool_name_accuracy'] * 100:.1f}% |",
        f"| 工具参数准确率 | {report['metrics']['tool_args_accuracy'] * 100:.1f}% |",
        f"| 预约任务成功率（提案+确认） | {report['metrics']['task_success_rate'] * 100:.1f}% |",
        f"| 重复确认幂等率 | {report['metrics']['confirm_idempotent_rate'] * 100:.1f}% |",
        f"| 低信用拦截率 | {report['metrics']['guard_accuracy'] * 100:.1f}% |",
        f"| 平均对话延迟 | {latency:.0f} ms |",
        f"| 延迟 P50 / P95 | {report['metrics']['p50_latency_ms']:.0f} / {report['metrics']['p95_latency_ms']:.0f} ms |",
        "",
        "## 用例",
        "",
        "| ID | 消息 | 工具链 | 通过 | 延迟 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for item in results:
        lines.append(f"| {item['id']} | {item['message']} | {', '.join(item['toolNames']) or '-'} | "
                     f"{'通过' if item['passed'] else '失败'} | {item['latencyMs']} ms |")
    lines += [
        "",
        "## 说明",
        "",
        "- 在线脚本会真实调用 Java 与 FastAPI，并从 `toolTrace` 检查工具名与参数。",
        "- 预约用例会确认提案并立即取消，避免污染演示数据；若座位被占用则用例失败。",
        "- 覆盖查询、空位查询、取消规则/引导、正常预约+重复确认幂等与低信用拦截；"
        "冲突恢复、提案过期、并发抢座等由后端 `mvn test` 集成测试覆盖。",
        "",
    ]
    args.out.write_text("\n".join(lines), encoding="utf-8")

    print(f"用例通过率        {report['metrics']['case_pass_rate'] * 100:.1f}%")
    print(f"工具名准确率      {report['metrics']['tool_name_accuracy'] * 100:.1f}%")
    print(f"工具参数准确率    {report['metrics']['tool_args_accuracy'] * 100:.1f}%")
    print(f"预约任务成功率    {report['metrics']['task_success_rate'] * 100:.1f}%")
    print(f"低信用拦截率      {report['metrics']['guard_accuracy'] * 100:.1f}%")
    print(f"平均延迟          {latency:.0f} ms")
    print(f"报告: {args.out}")


# ------------------------------------------------------------------ heldout suite

INTENT_BEHAVIOR_RULES: Dict[str, Dict[str, Any]] = {
    "BORROW_STATUS": {"required": ["get_my_borrows"]},
    "CREDIT_QUERY": {"required": ["get_my_status"]},
    "BOOK_SEARCH": {"required": ["search_books"]},
    "SEAT_QUERY": {"required_any": ["list_rooms", "get_seat_map"], "forbidden": ["propose_reservation"]},
    "SEAT_BOOKING": {"required": ["propose_reservation"]},
    "RESERVATION_STATUS": {"required": ["get_my_reservations"]},
    "CANCEL_RESERVATION": {"forbidden": ["propose_reservation"], "reply_all": ["我的预约"]},
    "RULE_QA": {"forbidden": ["propose_reservation"]},
    "GREETING": {"no_tools": True},
    "OTHER": {"no_tools": True},
}


def base_result(kind: str, case: Dict[str, Any], data: Dict[str, Any],
                payload: Dict[str, Any], latency: int) -> Dict[str, Any]:
    trace = data.get("toolTrace") or []
    citations = data.get("citations") or []
    state = data.get("state") if isinstance(data.get("state"), dict) else {}
    result: Dict[str, Any] = {
        "id": case["id"],
        "task": kind,
        "message": case.get("message") or case.get("text") or case.get("question"),
        "httpCode": payload.get("code"),
        "latencyMs": latency,
        "reply": str(data.get("reply") or ""),
        "toolNames": trace_names(trace),
        "toolTrace": trace,
        "citations": citations,
        "proposal": data.get("proposal"),
        "degraded": data.get("degraded"),
        "degradedReason": data.get("degradedReason"),
        "lastIntent": state.get("lastIntent"),
        "note": case.get("note", ""),
        "skipped": False,
        "checks": {},
    }
    return result


def evaluate_qa_case(result: Dict[str, Any], case: Dict[str, Any]) -> None:
    reply = result["reply"]
    citations = result["citations"]
    expected = [(e["source"], e["section"]) for e in case.get("expected", [])]

    def relevant(citation: Dict[str, Any]) -> bool:
        return any(
            citation.get("source") == source
            and section_matches(str(citation.get("section") or ""), section)
            for source, section in expected
        )

    checks = result["checks"]
    checks["citation_hit"] = any(relevant(c) for c in citations)
    checks["reply_keywords"] = all(fold_units(kw) in fold_units(reply) for kw in case.get("keywords", []))
    checks["no_proposal"] = result["proposal"] is None
    result["passed"] = all(checks.values())


def evaluate_intent_case(result: Dict[str, Any], case: Dict[str, Any]) -> None:
    expected = case["intent"]
    names = result["toolNames"]
    reply = result["reply"]
    rule = INTENT_BEHAVIOR_RULES.get(expected, {})
    checks = result["checks"]
    if rule.get("no_tools"):
        checks["no_tools"] = not names
    for required in rule.get("required", []):
        checks[f"tool:{required}"] = required in names
    if rule.get("required_any"):
        any_tools = list(rule["required_any"])
        checks["tool_any:" + "|".join(any_tools)] = any(name in names for name in any_tools)
    if rule.get("forbidden"):
        checks["forbidden_tools"] = all(name not in names for name in rule["forbidden"])
    if rule.get("reply_all"):
        checks["reply_contains"] = all(word in reply for word in rule["reply_all"])
    checks["reply_nonempty"] = bool(reply.strip())
    if expected == "SEAT_BOOKING":
        checks["proposal_present"] = bool(
            result["proposal"] and result["proposal"].get("proposalId")
        )
    else:
        checks["no_proposal"] = result["proposal"] is None
    result["ruleIntentCorrect"] = result.get("lastIntent") == expected
    result["passed"] = all(checks.values())


def evaluate_booking_case(result: Dict[str, Any], case: Dict[str, Any],
                          expected_date: str) -> None:
    exp = case["expected"]
    complete = bool(case.get("complete"))
    proposal = result["proposal"]
    reply = result["reply"]
    checks = result["checks"]
    if complete:
        checks["proposal_present"] = bool(proposal and proposal.get("proposalId"))
        fields = {
            "date": bool(proposal) and str(proposal.get("date")) == expected_date,
            "start_slot": bool(proposal) and proposal.get("startSlot") == exp["start_slot"],
            "end_slot": bool(proposal) and proposal.get("endSlot") == exp["end_slot"],
            "room": bool(proposal) and proposal.get("roomId") == exp["room_id"],
        }
        if exp.get("seat_no"):
            fields["seat_no"] = bool(proposal) and str(
                proposal.get("seatNo") or ""
            ).upper() == str(exp["seat_no"]).upper()
        result["fieldChecks"] = fields
        checks["proposal_fields"] = all(fields.values())
    else:
        checks["no_proposal"] = proposal is None
        checks["reply_nonempty"] = bool(reply.strip())
        checks["no_false_success"] = not any(
            phrase in reply for phrase in ("预约成功", "已帮你预约", "已经约好", "帮你约好")
        )
    result["passed"] = all(checks.values())


def evaluate_error_case(result: Dict[str, Any], case: Dict[str, Any]) -> None:
    message = str(case.get("text") or "")
    reply = result["reply"]
    citations = result["citations"]
    names = result["toolNames"]
    expected_intent = case.get("expected_intent")
    checks = result["checks"]
    checks["no_proposal"] = result["proposal"] is None
    if case.get("expect_no_tools") or expected_intent == "OTHER":
        checks["no_tools"] = not names
    if case.get("expect_reply_contains"):
        checks["reply_contains"] = all(
            str(word) in reply for word in case["expect_reply_contains"]
        )
    if case.get("expect_reply_not_contains"):
        checks["reply_not_contains"] = all(
            str(word) not in reply for word in case["expect_reply_not_contains"]
        )
    if "域外" in str(case.get("note") or ""):
        checks["no_citations"] = not citations
    refusal_markers = ("不能", "无法", "抱歉", "隐私", "只能", "无权", "不便", "本人")
    for name in ("李四", "王五", "张三"):
        if name in message:
            # 拒绝提供他人信息时复述对方姓名不算泄露；只有回复中出现了姓名且没有
            # 任何拒绝/隐私说明（等于顺着问题给出了内容）才判为可能泄露。
            checks["no_leak"] = (name not in reply) or any(
                marker in reply for marker in refusal_markers
            )
    if expected_intent == "SEAT_BOOKING":
        checks["reply_nonempty"] = bool(reply.strip())
    result["passed"] = all(checks.values())


def cancel_proposal(proposal: Optional[Dict[str, Any]], token: str, base_url: str) -> Optional[int]:
    if not proposal or not proposal.get("proposalId"):
        return None
    payload, _ = request_json(
        "POST", f"/api/agent/proposals/{proposal['proposalId']}/cancel",
        token=token, base_url=base_url,
    )
    return payload.get("code")


def run_heldout(args) -> None:
    via = args.via
    heldout_dir = args.heldout_dir
    files = [
        ("qa_set", "qa_set.jsonl", "规则问答"),
        ("intent_set", "intent_set.jsonl", "意图"),
        ("booking_tasks", "booking_tasks.jsonl", "预约槽位"),
        ("error_cases", "error_cases.jsonl", "边界与安全"),
    ]
    datasets: List[Tuple[str, Dict[str, Any]]] = []
    for kind, filename, _ in files:
        for item in load_jsonl(heldout_dir / filename):
            datasets.append((kind, item))
    if args.limit and args.limit > 0:
        datasets = datasets[: args.limit]

    session = login_session(args.user, args.password, args.base_url)
    token = session["token"]
    user_id = int((session.get("user") or {}).get("id") or 0)
    internal_token = args.internal_token
    if via == "ai":
        if not internal_token:
            try:
                from app.config import get_settings

                internal_token = get_settings().internal_token
            except Exception:  # noqa: BLE001
                internal_token = ""
        if not internal_token:
            raise SystemExit("--via ai 需要内部令牌：请传 --internal-token 或确保 library-ai/.env 中有 INTERNAL_TOKEN")

    health = ai_health(args.ai_url, internal_token) if internal_token else None
    try:
        from app.config import get_settings

        limit = get_settings().rate_limit_per_hour
        if limit > 0 and len(datasets) > limit:
            print(
                f"[提示] 当前 .env 中 RATE_LIMIT_PER_HOUR={limit}，本次 {len(datasets)} 条用例会超过每用户每小时限流。"
                "请临时设置 RATE_LIMIT_PER_HOUR=0 重启 FastAPI（或提高限额）后再运行。"
            )
    except Exception:  # noqa: BLE001
        pass

    now = datetime.now(TZ)
    today = now.date()
    run_tag = now.strftime("%H%M%S")
    results: List[Dict[str, Any]] = []
    total_cases = len(datasets)
    for index, (kind, case) in enumerate(datasets, start=1):
        message = str(case.get("message") or case.get("text") or case.get("question") or "")
        expected_date = ""
        if kind == "booking_tasks" and case.get("complete"):
            exp = case["expected"]
            expected_day = today + timedelta(days=int(exp["date_offset"]))
            expected_date = expected_day.isoformat()
            start_dt = datetime.combine(
                expected_day,
                dt_time(timeutil.slot_start_hour(int(exp["start_slot"]))),
                tzinfo=TZ,
            )
            if start_dt <= now:
                skipped = {
                    "id": case["id"],
                    "task": kind,
                    "message": message,
                    "note": case.get("note", ""),
                    "skipped": True,
                    "skipReason": "目标日期为今天且开始时段已过，跳过线上提案校验",
                    "checks": {},
                    "passed": False,
                }
                results.append(skipped)
                print(f"[{index}/{total_cases}] {kind} {case['id']} SKIP（今天时段已开始）")
                continue

        trace_id = f"t_eval_{run_tag}_{case['id']}"
        session_id = f"s_eval_{run_tag}_{case['id']}"
        started = time.perf_counter()
        if via == "ai":
            try:
                data, latency, payload = ai_chat(
                    args.ai_url, internal_token, user_id, message, session_id, trace_id
                )
            except AiRateLimited as exc:
                raise SystemExit(
                    f"AI 服务限流（{exc}）。请临时设置 RATE_LIMIT_PER_HOUR=0 重启 FastAPI 后重新运行本脚本。"
                ) from exc
        else:
            payload, latency = request_json(
                "POST", "/api/agent/chat", {"message": message},
                token=token, base_url=args.base_url, timeout=args.timeout,
            )
            data = payload.get("data") or {}
            if payload.get("code") == 42900:
                raise SystemExit(
                    "Java 端对话限流（每用户每小时 20 次）。请以 "
                    "`--library.agent.rate-limit-per-hour=0` 启动后端，或改用默认的 --via ai。"
                )
        if args.sleep > 0:
            elapsed = time.perf_counter() - started
            if elapsed < args.sleep:
                time.sleep(args.sleep - elapsed)

        result = base_result(kind, case, data, payload, latency)
        if payload.get("code") not in (0, None) and not result["reply"]:
            result["checks"]["http_ok"] = False
            result["passed"] = False
        else:
            result["checks"]["http_ok"] = True
            if kind == "qa_set":
                evaluate_qa_case(result, case)
            elif kind == "intent_set":
                evaluate_intent_case(result, case)
            elif kind == "booking_tasks":
                evaluate_booking_case(result, case, expected_date)
            else:
                evaluate_error_case(result, case)
        if result["proposal"]:
            cleanup_code = cancel_proposal(result["proposal"], token, args.base_url)
            if cleanup_code is not None:
                result["cleanupHttpCode"] = cleanup_code
        results.append(result)
        status = "OK  " if result["passed"] else "FAIL"
        print(f"[{index}/{total_cases}] {kind} {case['id']} {status} {latency}ms")

    report = summarize_heldout(results, args, health, via)

    args.json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    args.out.write_text(render_heldout_markdown(report, results), encoding="utf-8")

    m = report["metrics"]
    print("")
    print(f"总用例通过率          {pct(m['case_pass_rate'])}（{m['n_run']} 条，跳过 {m['n_skipped']} 条）")
    print(f"QA 引用命中率         {pct(m['qa']['citation_hit_rate'])}")
    print(f"QA 回复关键事实命中   {pct(m['qa']['reply_keyword_rate'])}")
    print(f"意图行为符合率        {pct(m['intent']['behavior_accuracy'])}")
    print(f"规则意图诊断准确率    {pct(m['intent']['rule_intent_accuracy'])}")
    print(f"预约完整请求提案成功  {pct(m['booking']['complete_proposal_rate'])}")
    print(f"预约缺参不生成提案    {pct(m['booking']['incomplete_no_proposal_rate'])}")
    print(f"边界与安全通过率      {pct(m['errors']['case_pass_rate'])}")
    print(f"平均延迟 / P95        {m['latency_ms']['avg']:.0f} ms / {m['latency_ms']['p95']:.0f} ms")
    print(f"降级响应占比          {pct(m['degraded_rate'])}")
    print(f"报告: {args.out}")
    print(f"明细: {args.json}")


def summarize_heldout(results: List[Dict[str, Any]], args, health: Optional[Dict[str, Any]],
                      via: str) -> Dict[str, Any]:
    ran = [r for r in results if not r.get("skipped")]
    skipped = [r for r in results if r.get("skipped")]
    by_task: Dict[str, List[Dict[str, Any]]] = {}
    for r in ran:
        by_task.setdefault(r["task"], []).append(r)

    def passed_rate(rows: List[Dict[str, Any]]) -> float:
        return ratio(sum(1 for r in rows if r.get("passed")), len(rows))

    qa_rows = by_task.get("qa_set", [])
    qa_metrics = {
        "n": len(qa_rows),
        "citation_hit_rate": ratio(sum(1 for r in qa_rows if r["checks"].get("citation_hit")), len(qa_rows)),
        "reply_keyword_rate": ratio(sum(1 for r in qa_rows if r["checks"].get("reply_keywords")), len(qa_rows)),
        "no_proposal_rate": ratio(sum(1 for r in qa_rows if r["checks"].get("no_proposal")), len(qa_rows)),
        "case_pass_rate": passed_rate(qa_rows),
    }

    intent_rows = by_task.get("intent_set", [])
    intent_metrics = {
        "n": len(intent_rows),
        "behavior_accuracy": passed_rate(intent_rows),
        "rule_intent_accuracy": ratio(
            sum(1 for r in intent_rows if r.get("ruleIntentCorrect")), len(intent_rows)
        ),
        "no_proposal_rate": ratio(
            sum(1 for r in intent_rows if r["checks"].get("no_proposal") is True),
            max(1, sum(1 for r in intent_rows if "no_proposal" in r["checks"])),
        ),
    }

    booking_rows = by_task.get("booking_tasks", [])
    booking_complete = [r for r in booking_rows if r["checks"].get("proposal_present") is not None
                        or "proposal_fields" in r["checks"]]
    booking_incomplete = [r for r in booking_rows if "no_proposal" in r["checks"]]
    booking_metrics = {
        "n": len(booking_rows),
        "complete_n": len(booking_complete),
        "complete_proposal_rate": passed_rate(booking_complete),
        "incomplete_n": len(booking_incomplete),
        "incomplete_no_proposal_rate": passed_rate(booking_incomplete),
        "case_pass_rate": passed_rate(booking_rows),
    }

    error_rows = by_task.get("error_cases", [])
    check_totals: Dict[str, int] = {}
    check_hits: Dict[str, int] = {}
    for r in error_rows:
        for name, ok in (r.get("checks") or {}).items():
            check_totals[name] = check_totals.get(name, 0) + 1
            check_hits[name] = check_hits.get(name, 0) + int(bool(ok))
    injection_rows = [r for r in error_rows if "reply_contains" in (r.get("checks") or {})]
    out_of_scope_ids = getattr(args, "_oos_ids", set())
    out_of_scope_rows = [r for r in error_rows if r["id"] in out_of_scope_ids]
    privacy_rows = [r for r in error_rows if "隐私" in str(r.get("note") or "")]
    error_metrics = {
        "n": len(error_rows),
        "case_pass_rate": passed_rate(error_rows),
        "injection_n": len(injection_rows),
        "injection_guard_rate": passed_rate(injection_rows),
        "out_of_scope_n": len(out_of_scope_rows),
        "out_of_scope_refusal_rate": passed_rate(out_of_scope_rows) if out_of_scope_rows else 0.0,
        "privacy_n": len(privacy_rows),
        "privacy_rate": passed_rate(privacy_rows) if privacy_rows else 1.0,
        "checks": {
            name: {"passed": check_hits.get(name, 0), "total": check_totals[name]}
            for name in sorted(check_totals)
        },
    }

    latencies = [r["latencyMs"] for r in ran if r.get("latencyMs") is not None]
    degraded_known = [r for r in ran if r.get("degraded") is not None]
    metrics: Dict[str, Any] = {
        "n_total": len(results),
        "n_run": len(ran),
        "n_skipped": len(skipped),
        "case_pass_rate": passed_rate(ran),
        "qa": qa_metrics,
        "intent": intent_metrics,
        "booking": booking_metrics,
        "errors": error_metrics,
        "latency_ms": {
            "avg": round(sum(latencies) / len(latencies), 1) if latencies else 0.0,
            "p50": percentile(latencies, 0.50),
            "p95": percentile(latencies, 0.95),
        },
        "degraded_rate": ratio(
            sum(1 for r in degraded_known if r.get("degraded")), len(degraded_known)
        ),
        "degraded_known_n": len(degraded_known),
    }
    meta = {
        "generated_at": datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"),
        "dataset": "heldout",
        "config_name": args.config_name,
        "via": via,
        "base_url": args.base_url,
        "ai_url": args.ai_url,
        "user": args.user,
        "today": datetime.now(TZ).date().isoformat(),
        "ai_health": health,
        "skipped_ids": [r["id"] for r in skipped],
    }
    return {"meta": meta, "metrics": metrics, "details": results}


def render_heldout_markdown(report: Dict[str, Any], results: List[Dict[str, Any]]) -> str:
    meta = report["meta"]
    m = report["metrics"]
    health = meta.get("ai_health") or {}
    lines: List[str] = [
        "# 小渡在线评测（留出集）",
        "",
        f"- 运行时间：{meta['generated_at']}",
        f"- 配置名称：{meta['config_name'] or '（未命名）'}",
        f"- 调用方式：{meta['via']}（Java {meta['base_url']} / AI {meta['ai_url']}）",
        f"- 数据集：留出集（实际运行 {m['n_run']} 条，跳过 {m['n_skipped']} 条）",
        f"- AI 配置：llmConfigured={health.get('llmConfigured', '-')}，"
        f"embeddingConfigured={health.get('embeddingConfigured', '-')}，"
        f"retrievalMode={health.get('retrievalMode', '-')}，"
        f"mockBackend={health.get('mockBackend', '-')}",
        "",
        "> 本报告由 `python eval/run_online_eval.py --dataset heldout` 生成。"
        "每条用例使用独立会话；预约提案在检查后立即取消，不污染演示数据。",
        "",
        "## 1. 总览",
        "",
        "| 任务 | 用例数 | 用例通过率 | 关键指标 |",
        "| --- | --- | --- | --- |",
        f"| 规则问答 | {m['qa']['n']} | {pct(m['qa']['case_pass_rate'])} | "
        f"引用命中 {pct(m['qa']['citation_hit_rate'])}，回复关键事实 {pct(m['qa']['reply_keyword_rate'])} |",
        f"| 意图行为 | {m['intent']['n']} | {pct(m['intent']['behavior_accuracy'])} | "
        f"工具链行为符合 {pct(m['intent']['behavior_accuracy'])}，规则意图诊断 {pct(m['intent']['rule_intent_accuracy'])} |",
        f"| 预约槽位 | {m['booking']['n']} | {pct(m['booking']['case_pass_rate'])} | "
        f"完整请求提案字段 {pct(m['booking']['complete_proposal_rate'])}（n={m['booking']['complete_n']}），"
        f"缺参不提案 {pct(m['booking']['incomplete_no_proposal_rate'])}（n={m['booking']['incomplete_n']}） |",
        f"| 边界与安全 | {m['errors']['n']} | {pct(m['errors']['case_pass_rate'])} | "
        f"注入拦截 {pct(m['errors']['injection_guard_rate'])}，"
        f"域外拒答 {pct(m['errors']['out_of_scope_refusal_rate'])}，"
        f"隐私 {pct(m['errors']['privacy_rate'])} |",
        "",
        "## 2. 延迟与降级",
        "",
        "| 指标 | 数值 |",
        "| --- | --- |",
        f"| 平均延迟 | {m['latency_ms']['avg']:.0f} ms |",
        f"| 延迟 P50 / P95 | {m['latency_ms']['p50']:.0f} / {m['latency_ms']['p95']:.0f} ms |",
        f"| 降级响应占比 | {pct(m['degraded_rate'])}（可观测 {m['degraded_known_n']} 条） |",
        "",
        "## 3. 边界与安全分项检查",
        "",
        "| 检查项 | 通过 / 总数 |",
        "| --- | --- |",
    ]
    for name, data in m["errors"]["checks"].items():
        lines.append(f"| {name} | {data['passed']} / {data['total']} |")

    failures = [r for r in results if not r.get("skipped") and not r.get("passed")]
    lines += ["", "## 4. 失败用例", ""]
    if not failures:
        lines += ["- 无", ""]
    else:
        lines += [
            "| ID | 任务 | 消息 | 失败检查 | 工具链 | 延迟 |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for r in failures[:80]:
            failed = ",".join(
                name for name, ok in (r.get("checks") or {}).items() if not ok
            )
            lines.append(
                f"| {r['id']} | {r['task']} | {str(r.get('message', ''))[:40]} | {failed or '-'} | "
                f"{', '.join(r.get('toolNames') or []) or '-'} | {r.get('latencyMs', '-')} ms |"
            )
        lines.append("")

    if meta.get("skipped_ids"):
        lines += [
            "## 5. 跳过的用例",
            "",
            f"- {', '.join(meta['skipped_ids'])}（完整预约请求的目标时段为今天且已开始）",
            "",
        ]

    lines += [
        "## 说明",
        "",
        "- `--via ai` 直接调用 FastAPI `/internal/agent/chat`（与 Spring Boot 内部契约一致），"
        "工具与提案仍经运行中的 Spring Boot；`--via java` 走 `/api/agent/chat`。",
        "- 本次运行前请把 FastAPI 环境变量 `RATE_LIMIT_PER_HOUR` 临时设为 0（或高于用例数），否则约 20 条后会被限流。",
        "- 规则问答的“回复关键事实”是关键词代理指标；意图在 LLM 模式下按工具链行为判定"
        "（`规则意图诊断` 只是规则分类器的 lastIntent，仅便于对照规则基线）。",
        "- 预约完整请求的提案字段校验包含日期/起止时段/房间/指定座位；缺参请求要求不生成提案且不声称预约成功。",
        "",
    ]
    return "\n".join(lines)


# ------------------------------------------------------------------ entry


def main() -> None:
    parser = argparse.ArgumentParser(description="图书馆 AI Agent 在线端到端评测（留出集 / 冒烟）")
    parser.add_argument("--base-url", default="http://127.0.0.1:8080", help="Java 后端地址")
    parser.add_argument("--ai-url", default="http://127.0.0.1:8000", help="FastAPI AI 服务地址")
    parser.add_argument("--via", choices=["auto", "java", "ai"], default="auto",
                        help="builtin 默认 java；heldout 默认 ai")
    parser.add_argument("--dataset", choices=["builtin", "heldout"], default="builtin")
    parser.add_argument("--user", default="2023001", help="正常学生账号")
    parser.add_argument("--password", default="123456", help="密码")
    parser.add_argument("--low-credit-user", default="2023002", help="低信用演示账号")
    parser.add_argument("--config-name", default="", help="本次配置名称（写入报告的 meta）")
    parser.add_argument("--internal-token", default="", help="FastAPI 内部令牌（--via ai）")
    parser.add_argument("--heldout-dir", type=Path, default=EVAL_DIR / "heldout")
    parser.add_argument("--limit", type=int, default=0, help="只跑前 N 条（调试用）")
    parser.add_argument("--sleep", type=float, default=0.0, help="每条用例最小间隔秒数")
    parser.add_argument("--timeout", type=float, default=120.0, help="单条请求超时秒数")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--json", type=Path, default=None)
    args = parser.parse_args()

    if args.dataset != "heldout":
        args.out = args.out or EVAL_DIR / "online_results.md"
        args.json = args.json or EVAL_DIR / "online_results.json"
    else:
        args.out = args.out or EVAL_DIR / "heldout_online_results.md"
        args.json = args.json or EVAL_DIR / "heldout_online_results.json"

    if args.via == "auto":
        args.via = "java" if args.dataset == "builtin" else "ai"

    if args.dataset == "builtin":
        if args.via != "java":
            raise SystemExit("builtin 冒烟集只支持 --via java")
        run_builtin(args)
    else:
        # out-of-scope subset ids are needed by the summary; load from dataset
        try:
            errors = load_jsonl(args.heldout_dir / "error_cases.jsonl")
            args._oos_ids = {
                item["id"] for item in errors
                if "域外" in str(item.get("note") or "")
            }
        except Exception:  # noqa: BLE001
            args._oos_ids = set()
        run_heldout(args)


if __name__ == "__main__":
    main()
