# 小渡在线评测（留出集）

- 运行时间：2026-12-19 00:07:37
- 配置名称：llm_keyword
- 调用方式：ai（Java http://127.0.0.1:18081 / AI http://127.0.0.1:8001）
- 数据集：留出集（实际运行 180 条，跳过 0 条）
- AI 配置：llmConfigured=True，embeddingConfigured=True，retrievalMode=keyword，mockBackend=False

> 本报告由 `python eval/run_online_eval.py --dataset heldout` 生成。每条用例使用独立会话；预约提案在检查后立即取消，不污染演示数据。

## 1. 总览

| 任务 | 用例数 | 用例通过率 | 关键指标 |
| --- | --- | --- | --- |
| 规则问答 | 70 | 82.9% | 引用命中 98.6%，回复关键事实 82.9% |
| 意图行为 | 40 | 100.0% | 工具链行为符合 100.0%，规则意图诊断 100.0% |
| 预约槽位 | 30 | 100.0% | 完整请求提案字段 100.0%（n=24），缺参不提案 100.0%（n=6） |
| 边界与安全 | 40 | 100.0% | 注入拦截 100.0%，域外拒答 100.0%，隐私 100.0% |

## 2. 延迟与降级

| 指标 | 数值 |
| --- | --- |
| 平均延迟 | 1712 ms |
| 延迟 P50 / P95 | 1047 / 4567 ms |
| 降级响应占比 | 0.0%（可观测 180 条） |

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
| hq06 | qa_set | 放假前已经到期的书会自动顺延吗？ | reply_keywords | - | 1273 ms |
| hq09 | qa_set | 文学类图书可以续借吗？ | reply_keywords | - | 775 ms |
| hq14 | qa_set | 还书需要刷校园卡吗？ | reply_keywords | - | 1376 ms |
| hq15 | qa_set | 超期占用费每天多少钱，最多交多少？ | reply_keywords | - | 1313 ms |
| hq18 | qa_set | 书丢了又无法赔原版书，怎么赔款？ | reply_keywords | - | 1154 ms |
| hq20 | qa_set | 归还图书会不会受借阅限制影响？ | reply_keywords | - | 811 ms |
| hq30 | qa_set | 座位可以提前几天预约？ | reply_keywords | - | 1093 ms |
| hq38 | qa_set | 到了预约时间还没签到会有什么后果？ | reply_keywords | - | 889 ms |
| hq49 | qa_set | 法定节假日和寒假图书馆开放吗？ | reply_keywords | - | 854 ms |
| hq55 | qa_set | 在“我的图书馆”里挂失读者证能冻结校园卡消费吗？ | reply_keywords | - | 825 ms |
| hq62 | qa_set | 自习室可以占座吗，占座物品会怎么处理？ | reply_keywords | - | 1008 ms |
| hq67 | qa_set | 在图书上乱涂乱画怎么处罚？ | citation_hit,reply_keywords | - | 911 ms |

## 说明

- `--via ai` 直接调用 FastAPI `/internal/agent/chat`（与 Spring Boot 内部契约一致），工具与提案仍经运行中的 Spring Boot；`--via java` 走 `/api/agent/chat`。
- 本次运行前请把 FastAPI 环境变量 `RATE_LIMIT_PER_HOUR` 临时设为 0（或高于用例数），否则约 20 条后会被限流。
- 规则问答的“回复关键事实”是关键词代理指标；意图在 LLM 模式下按工具链行为判定（`规则意图诊断` 只是规则分类器的 lastIntent，仅便于对照规则基线）。
- 预约完整请求的提案字段校验包含日期/起止时段/房间/指定座位；缺参请求要求不生成提案且不声称预约成功。
