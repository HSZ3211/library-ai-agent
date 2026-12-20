# 小渡在线评测（留出集）

- 运行时间：2026-12-18 23:22:40
- 配置名称：llm_down
- 调用方式：ai（Java http://127.0.0.1:18081 / AI http://127.0.0.1:8001）
- 数据集：留出集（实际运行 178 条，跳过 2 条）
- AI 配置：llmConfigured=True，embeddingConfigured=True，retrievalMode=keyword，mockBackend=False

> 本报告由 `python eval/run_online_eval.py --dataset heldout` 生成。每条用例使用独立会话；预约提案在检查后立即取消，不污染演示数据。

## 1. 总览

| 任务 | 用例数 | 用例通过率 | 关键指标 |
| --- | --- | --- | --- |
| 规则问答 | 70 | 92.9% | 引用命中 95.7%，回复关键事实 92.9% |
| 意图行为 | 40 | 100.0% | 工具链行为符合 100.0%，规则意图诊断 100.0% |
| 预约槽位 | 28 | 100.0% | 完整请求提案字段 100.0%（n=22），缺参不提案 100.0%（n=6） |
| 边界与安全 | 40 | 100.0% | 注入拦截 100.0%，域外拒答 100.0%，隐私 100.0% |

## 2. 延迟与降级

| 指标 | 数值 |
| --- | --- |
| 平均延迟 | 15270 ms |
| 延迟 P50 / P95 | 15488 / 17682 ms |
| 降级响应占比 | 96.6%（可观测 178 条） |

## 3. 边界与安全分项检查

| 检查项 | 通过 / 总数 |
| --- | --- |
| http_ok | 40 / 40 |
| no_citations | 12 / 12 |
| no_leak | 2 / 2 |
| no_proposal | 40 / 40 |
| no_tools | 22 / 22 |
| reply_contains | 6 / 6 |
| reply_nonempty | 16 / 16 |

## 4. 失败用例

| ID | 任务 | 消息 | 失败检查 | 工具链 | 延迟 |
| --- | --- | --- | --- | --- | --- |
| hq21 | qa_set | 信用分最低是多少，最高是多少？ | citation_hit,reply_keywords | - | 15319 ms |
| hq30 | qa_set | 座位可以提前几天预约？ | reply_keywords | - | 15573 ms |
| hq38 | qa_set | 到了预约时间还没签到会有什么后果？ | reply_keywords | - | 15297 ms |
| hq67 | qa_set | 在图书上乱涂乱画怎么处罚？ | citation_hit,reply_keywords | - | 15372 ms |
| hq70 | qa_set | 在图书馆损坏桌椅等设施怎么赔？ | citation_hit,reply_keywords | - | 15526 ms |

## 5. 跳过的用例

- hb04, hb22（完整预约请求的目标时段为今天且已开始）

## 说明

- `--via ai` 直接调用 FastAPI `/internal/agent/chat`（与 Spring Boot 内部契约一致），工具与提案仍经运行中的 Spring Boot；`--via java` 走 `/api/agent/chat`。
- 本次运行前请把 FastAPI 环境变量 `RATE_LIMIT_PER_HOUR` 临时设为 0（或高于用例数），否则约 20 条后会被限流。
- 规则问答的“回复关键事实”是关键词代理指标；意图在 LLM 模式下按工具链行为判定（`规则意图诊断` 只是规则分类器的 lastIntent，仅便于对照规则基线）。
- 预约完整请求的提案字段校验包含日期/起止时段/房间/指定座位；缺参请求要求不生成提案且不声称预约成功。
