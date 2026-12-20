# 论文第 5、6 章实验数据汇总

> 由 `python eval/summarize_results.py` 从各 JSON 明细自动生成；指标口径见 `eval/README.md`。

## 1. 第 5 章：检索消融（留出集 QA 70 题）

- 数据集：heldout，70 题，Top-K=4
- Embedding：BAAI/bge-m3，知识库分块 57，向量索引 57
- 运行时间：2026-12-18 21:32:46

| 模式 | Recall@1 | Recall@3 | Recall@4 | MRR | 引用准确率 | 回答正确率 | 降级题数 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| keyword | 90.0% | 95.7% | 98.6% | 0.933 | 90.0% | 92.9% | 0 |
| vector | 78.6% | 95.7% | 100.0% | 0.880 | 78.6% | 97.1% | 0 |
| hybrid | 94.3% | 100.0% | 100.0% | 0.971 | 94.3% | 100.0% | 0 |

95% Bootstrap 置信区间：

| 模式 | Recall@4 | MRR | 引用准确率 | 回答正确率 |
| --- | --- | --- | --- | --- |
| keyword | 98.6% [95.7, 100.0] | 0.933 [0.882, 0.982] | 90.0% [82.9, 97.1] | 92.9% [87.1, 98.6] |
| vector | 100.0% [100.0, 100.0] | 0.880 [0.823, 0.932] | 78.6% [68.6, 87.1] | 97.1% [92.9, 100.0] |
| hybrid | 100.0% [100.0, 100.0] | 0.971 [0.943, 0.993] | 94.3% [88.6, 98.6] | 100.0% [100.0, 100.0] |

## 2. 第 6 章：在线留出集多配置对比（留出集 180 条）

| 配置 | 总通过率 | QA 引用命中 | QA 字面关键事实 | QA 语义正确率 | 意图行为 | 完整预约提案 | 缺参不提案 | 边界安全 | 注入拦截 | 域外拒答 | 平均延迟 | P95 延迟 | 降级占比 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 规则基线（无 LLM，关键词检索） | 97.2% | 95.7% | 92.9% | 97.1% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 269 ms | 1404 ms | 100.0% |
| LLM + 关键词检索 + 护栏 | 93.3% | 98.6% | 82.9% | 98.6% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 1712 ms | 4567 ms | 0.0% |
| LLM + 向量检索 + 护栏 | 未生成 | - | - | - | - | - | - | - | - | - | - | - | - |
| LLM + 混合检索(RRF) + 护栏 | 94.4% | 100.0% | 85.7% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 1922 ms | 5378 ms | 0.0% |

- `llm_vector` 本轮未重跑：DeepSeek 余额不足时该组几乎全部降级为规则模式，结果已作废；充值后以 `RAG_MODE=vector` 重跑即可（命令见 `eval/README.md` §1.4）。

- **规则基线（无 LLM，关键词检索）**：rule_baseline，via=ai，AI 配置={"status": "ok", "version": "0.1.0", "time": "2026-12-19 00:14:04", "llmConfigured": false, "embeddingConfigured": false, "mockBackend": false, "enableP1Tools": true, "proposalGuard": true, "retrievalMode": "keyword", "ragMode": "keyword", "knowledgeDocuments": 7, "knowledgeChunks": 57, "vectorChunks": 57}
- **LLM + 关键词检索 + 护栏**：llm_keyword，via=ai，AI 配置={"status": "ok", "version": "0.1.0", "time": "2026-12-19 00:02:28", "llmConfigured": true, "embeddingConfigured": true, "mockBackend": false, "enableP1Tools": true, "proposalGuard": true, "retrievalMode": "keyword", "ragMode": "keyword", "knowledgeDocuments": 7, "knowledgeChunks": 57, "vectorChunks": 57}
- **LLM + 混合检索(RRF) + 护栏**：llm_hybrid，via=ai，AI 配置={"status": "ok", "version": "0.1.0", "time": "2026-12-19 00:07:45", "llmConfigured": true, "embeddingConfigured": true, "mockBackend": false, "enableP1Tools": true, "proposalGuard": true, "retrievalMode": "hybrid", "ragMode": "hybrid", "knowledgeDocuments": 7, "knowledgeChunks": 57, "vectorChunks": 57}

### 2.1 护栏消融与故障降级

| 配置 | 说明 | 总通过率 | 完整预约提案 | 缺参不提案 | 意图行为 | 边界安全 | QA 语义正确率 | 平均延迟 | 降级占比 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| LLM + 关键词检索 + 护栏 | PROPOSAL_GUARD=true（对照） | 93.3% | 100.0% | 100.0% | 100.0% | 100.0% | 98.6% | 1712 ms | 0.0% |
| LLM + 关键词检索（关闭护栏，消融） | PROPOSAL_GUARD=false | 90.5% | 90.9% | 100.0% | 100.0% | 95.0% | - | 1287 ms | 0.0% |
| LLM 故障降级（LLM 不可达） | LLM_BASE_URL 指向不可达地址 | 97.2% | 100.0% | 100.0% | 100.0% | 100.0% | - | 15270 ms | 96.6% |


## 3. 内置冒烟集（8 条，LLM + 关键词检索）

- 用例通过率 100.0%，工具名准确率 100.0%，工具参数准确率 100.0%，预约任务成功率 100.0%，重复确认幂等率 100.0%，平均延迟 2922 ms

## 4. 口径与说明

- 留出集 180 条：规则问答 70、意图 40、预约槽位 30（完整 24 / 缺参 6）、边界与安全 40；与开发集 154 条无重复问句。
- 运行时间：`rule_baseline` / `llm_keyword` / `llm_hybrid` 在 2026-12-19 00:0x 运行，180 条全部执行；`llm_guard_off` / `llm_down` 在 2026-12-18 23:xx 运行，跳过 2 条（hb04、hb22：目标日期为“今天”且开始时段在当时已过）。
- 规则基线为 Key 为空时的确定性模式（degraded=100%）；LLM 配置为 `deepseek-chat` + `BAAI/bge-m3`（1024 维），`RAG_MODE=keyword/vector/hybrid`，温度 0.2，`MAX_AGENT_STEPS=6`，默认带确定性参数校验护栏（非法时段/缺槽位/擅自改动用户时段时拦截 `propose_reservation`，可用 `PROPOSAL_GUARD=false` 关闭做消融）。
- `QA 字面关键事实` 是严格子串代理指标（仅归一化空格、大小写、Markdown 粗体、册/本量词）；LLM 回答语义正确但同义改写会被记为未命中，例如“累计不超过书价”→“累计不超过该书书价”、“3-5 倍”→“3–5 倍（连接号）”。`QA 语义正确率` 由 `python eval/judge_answers.py` 调用评审模型对 70 题逐条判定（允许同义改写，不改变字面指标），详见 `eval/semantic_judge_results.md`。
- 意图行为按工具链判定：如查询信用须调用 `get_my_status`、预约须调用 `propose_reservation`、问候/域外不调用工具；`hi12`（我的预约在哪里可以查看）已通过提示词与工具描述优化，LLM 配置下会先调用 `get_my_reservations` 展示实际记录。
- LLM 组平均延迟包含 1–4 次 DeepSeek API 调用；向量/混合组额外包含每次对话 1 次 Embedding 查询（约 0.5–1.1 s）；LLM 客户端对单次调用失败重试 1 次后仍失败才降级。
- `llm_down` 为故障注入配置：保留 Key 但把 `LLM_BASE_URL` 指向不可达地址，验证自动降级到确定性规则 Agent。178 条中 172 条 `degraded=true`（96.6%），其余 6 条为提示词注入用例——在调用 LLM 前即被规则拦截，因此不属于降级；总通过率 97.2% 与规则基线一致、QA 回复逐字相同。该次实验早于关闭 SDK 内置重试的优化，故失败等待延迟偏高（平均 15.3 s）。
