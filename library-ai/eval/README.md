# AI Agent 评测与消融实验

本目录提供三套评测脚本，对应用户论文的两类实验数据：

| 脚本 | 作用 | 依赖 |
| --- | --- | --- |
| `run_eval.py` | 离线评测：意图、槽位、边界 + 检索指标（可选关键词/向量/混合） | 无外部服务 |
| `run_ablation.py` | 检索消融：同一留出集上对比关键词 / 向量 / 混合检索（含 95% CI） | 向量/混合需 `EMBEDDING_API_KEY` + chromadb |
| `run_online_eval.py` | 在线端到端：`builtin` 8 条冒烟；`heldout` 180 条留出集（工具调用、提案、边界） | Java 8080 + FastAPI 8000（填 Key 后即 LLM 模式） |
| `judge_answers.py` | QA 语义正确性评审（LLM-as-judge）：对在线结果里的 70 道规则问答逐条判语义对错，补充 `metrics.qa.semantic_correct_rate` → `eval/semantic_judge_results.md` | 在线结果 JSON + `LLM_API_KEY` |
| `summarize_results.py` | 汇总第 5 章检索消融与第 6 章在线留出集多配置对比（含护栏消融/故障降级）→ `eval/summary_results.md` | 读取上面生成的结果 JSON |

---

## 1. 运行

### 1.1 离线评测（`run_eval.py`）

```bash
cd library-ai
python eval/run_eval.py                                   # 开发集，auto 检索模式
python eval/run_eval.py --retrieval-mode keyword          # 强制关键词检索
python eval/run_eval.py --retrieval-mode vector           # 需 EMBEDDING_API_KEY + 已建索引
python eval/run_eval.py --retrieval-mode hybrid           # 关键词 + 向量 RRF 融合
python eval/run_eval.py --data-dir eval/heldout \
  --retrieval-mode keyword \
  --out eval/heldout_results.md --json eval/heldout_results.json
```

输出：`eval/results.md`、`eval/results.json`（开发集）；`eval/heldout_results.*`（留出集）。
未配置 Embedding 时 `vector`/`hybrid` 会自动降级为关键词，报告 meta 中会记录请求模式与实际生效模式。

### 1.2 检索消融实验（`run_ablation.py`）

在留出集 70 道规则问答上单变量对比三种检索配置：

| 模式 | 说明 |
| --- | --- |
| `keyword` | BM25 风格词项加权 + 领域同义词扩展（不依赖外网） |
| `vector` | Embedding（默认硅基流动 `BAAI/bge-m3`）+ Chroma 余弦检索，距离阈值 `RAG_SCORE_THRESHOLD=0.65` |
| `hybrid` | 关键词 Top-2K + 向量 Top-2K，Reciprocal Rank Fusion（k=60）融合取 Top-K |

```bash
cd library-ai
python eval/run_ablation.py                               # 默认 heldout + 三种模式
python eval/run_ablation.py --rebuild-index               # 知识库变化后强制重建 Chroma 索引
python eval/run_ablation.py --dataset dev                 # 开发集对照（eval/ablation_retrieval_dev.*）
python eval/run_ablation.py --modes keyword,vector
```

- 需要向量模式时脚本会检查 `EMBEDDING_API_KEY`、chromadb 与本地索引；缺失时在报告“跳过说明”里写明原因并只跑可用模式。
- 输出 `eval/ablation_retrieval.md` / `.json`：总体指标、Bootstrap 1000 次的 95% 置信区间、相对关键词基线的变化（pp）、分类别指标、失败样例、降级题数（向量路失败后退回关键词的题数）。
- 运行环境需安装 `chromadb`（`pip install -r requirements.txt`；本机 `library-ai/.venv` 已额外安装 chromadb 1.5.9）。

### 1.3 在线端到端评测（`run_online_eval.py`）

#### （1）内置冒烟集 `builtin`（8 条，走 Java `/api/agent/chat`）

```bash
cd library-ai
python eval/run_online_eval.py
```

检查工具名/参数、空位查询不产生提案、取消规则/引导、正常预约 + 重复确认幂等、低信用拦截与延迟；输出 `eval/online_results.md` / `.json`。预约确认后会立即取消。

#### （2）留出集 `heldout`（180 条）

```bash
# 默认 --via ai：直接调用 FastAPI /internal/agent/chat（与 Java 内部契约一致，工具与提案仍走 Java）
python eval/run_online_eval.py --dataset heldout \
  --config-name rule_baseline \
  --out eval/heldout_online_results_rule_baseline.md \
  --json eval/heldout_online_results_rule_baseline.json

# 填 Key 后（完整 LLM 模式，按 RAG_MODE 区分配置名）：
python eval/run_online_eval.py --dataset heldout \
  --config-name llm_keyword \
  --out eval/heldout_online_results_llm_keyword.md \
  --json eval/heldout_online_results_llm_keyword.json
```

> 常用配置名：`rule_baseline`（Key 置空）、`llm_keyword` / `llm_vector` / `llm_hybrid`（`RAG_MODE=keyword|vector|hybrid`）、
> `llm_guard_off`（`PROPOSAL_GUARD=false`，护栏消融）、`llm_down`（保留 Key 但 `LLM_BASE_URL` 不可达，故障降级）。

前置条件与注意：

1. Java 8080（含演示数据）与 FastAPI 8000 已启动；演示账号 `2023001`（信用 100）。
2. **运行前把 FastAPI 的 `RATE_LIMIT_PER_HOUR` 临时设为 0**（默认 20 次/小时/用户，180 条会在约 20 条后被限流；脚本遇到 429 会中止并提示）。可在启动 uvicorn 前设置环境变量 `RATE_LIMIT_PER_HOUR=0`，或临时改 `.env` 后重启 FastAPI，跑完再改回 20。
3. 用 `--via java` 走 `/api/agent/chat` 也可以，但需让 Java 以 `--library.agent.rate-limit-per-hour=0` 启动，且拿不到 `degraded`/`lastIntent` 字段；默认 `--via ai`。
4. 每条用例使用独立会话；生成的预约提案在检查后立即通过 Java 接口取消。若完整预约用例的目标日期是“今天”且开始时段已过，会记为跳过（不计入通过率）。
5. 输出报告包含：总览（QA 引用命中/回复关键事实、意图行为、预约完整提案字段/缺参不提案、边界安全）、延迟 P50/P95、降级响应占比、边界分项（注入拦截、域外拒答、隐私等）、失败用例清单。

### 1.4 填 Key 后的完整实验流程（论文第 5、6 章数据）

1. 在 `library-ai/.env` 填入 `LLM_API_KEY`（默认 `LLM_BASE_URL=https://api.deepseek.com/v1`、`LLM_MODEL=deepseek-chat`）与 `EMBEDDING_API_KEY`（默认 `EMBEDDING_BASE_URL=https://api.siliconflow.cn/v1`、`EMBEDDING_MODEL=BAAI/bge-m3`）。
2. 重启 FastAPI（**临时 `RATE_LIMIT_PER_HOUR=0`**）与 Java；访问 `http://127.0.0.1:8000/internal/agent/health`（带 `X-Internal-Token`）确认 `llmConfigured=true`、`embeddingConfigured=true`、`vectorChunks>0`（若尚未建索引先执行第 3 步）。
3. 检索对比（第 5 章）：`python eval/run_ablation.py --dataset heldout --rebuild-index` → `eval/ablation_retrieval.md`（关键词 / 向量 / 混合各自的 Recall@1/3/4、MRR、引用准确率、回答正确率、95% CI、分类别、失败样例）。
4. 在线主实验（第 6 章）：按 `RAG_MODE=keyword|vector|hybrid` 启动 FastAPI（环境变量优先于 `.env`），分别运行：
   ```bash
   python eval/run_online_eval.py --dataset heldout --config-name llm_keyword \
     --out eval/heldout_online_results_llm_keyword.md --json eval/heldout_online_results_llm_keyword.json
   # 同理 --config-name llm_vector / llm_hybrid
   ```
   再跑一次 `python eval/run_online_eval.py` 确认内置冒烟集。
5. 对照配置：
   - **规则基线**：Key 置空（`LLM_API_KEY= EMBEDDING_API_KEY= RAG_MODE=keyword` 启动 FastAPI）重跑 `--dataset heldout --config-name rule_baseline`，得到 `eval/heldout_online_results_rule_baseline.md/.json`（全量 `degraded=true`）。离线另见 `eval/heldout_results.md/.json`。
   - **护栏消融（`llm_guard_off`）**：`RAG_MODE=keyword PROPOSAL_GUARD=false` 启动 FastAPI 后重跑留出集（对照 `llm_keyword` 的护栏开启配置）。默认 `PROPOSAL_GUARD=true`；关闭后模型调用 `propose_reservation` 时不再做确定性槽位/日期/时段一致性校验，用于量化护栏对预约提案参数正确率的作用。
   - **LLM 故障降级（`llm_down`）**：保留 `LLM_API_KEY`，把 `LLM_BASE_URL` 指向不可达地址（如 `http://127.0.0.1:9/v1`、`LLM_TIMEOUT_SECONDS=2`）重启 FastAPI 后重跑留出集：客户端重试 1 次后捕获异常自动降级，响应应全部 `degraded=true`（`degraded_rate`≈100%），指标应与规则基线接近。
   - **检索模式组合**：`RAG_MODE=keyword|vector|hybrid`（默认 `auto`：配置 Embedding 用向量，否则关键词），切换后需重启 FastAPI。
6. 语义判分：`python eval/judge_answers.py`（可用 `--only llm_keyword,llm_hybrid` 限定文件）对各结果 JSON 的 70 道 QA 做 LLM-as-judge 语义评审，写回 `metrics.qa.semantic_correct_rate` 并生成 `eval/semantic_judge_results.md`（结果缓存于 `eval/semantic_judge_cache.json`）。
7. 汇总：`python eval/summarize_results.py` 生成 `eval/summary_results.md`（主表 4 配置 + 护栏消融/故障降级表 + 语义正确率列）。
8. 说明：当前**未内置“纯 LLM（无 RAG、无工具）”配置**；若论文需要该消融组，可在现有 `loop.py` 外另加实验开关后再补跑。

---

## 2. 评测集

所有文件均为 UTF-8 JSONL，一行一个样本。`eval/` 下为开发集（154 条），`eval/heldout/` 下为独立留出集（180 条），两者字段与格式完全一致。

### 2.1 `qa_set.jsonl`：规则问答与检索（开发集 44 条 / 留出集 70 条）

```json
{
  "id": "hq01",
  "question": "本科生一次可以借多少本书，借多久？",
  "category": "借阅",
  "expected": [{"source": "borrow_rules.md", "section": "借阅期限"}],
  "keywords": ["10册", "30天"]
}
```

- `expected`：相关文档的 `source + section` 组合；新切分器的 `section` 为分层路径（如 `图书借阅规则 > 借阅期限`），评测按后缀匹配。
- `keywords`：检索片段中应出现的关键事实；匹配时忽略空格和大小写。
- 指标：Recall@1/3/4、MRR、引用准确率（Top1 命中期望章节）、回答正确率（Top3 片段覆盖关键词）。
- 留出集覆盖借阅、信用、预约、开放时间、读者服务（校园卡/我的图书馆/校园卡延期等）、阅览规则与违章处理，并尽量覆盖开发集未问到的章节；全部 70 个期望章节与关键词均经 `tests/test_eval_datasets.py` 校验存在于知识库。

### 2.2 `intent_set.jsonl`：意图识别（开发集 60 条 / 留出集 40 条）

```json
{"id": "hi01", "text": "帮我订明天下午3点到5点的座位，四层", "intent": "SEAT_BOOKING"}
```

- 意图集合：`SEAT_BOOKING`、`CANCEL_RESERVATION`、`RESERVATION_STATUS`、`CREDIT_QUERY`、`BORROW_STATUS`、`BOOK_SEARCH`、`SEAT_QUERY`、`RULE_QA`、`GREETING`、`OTHER`。
- 留出集每类 4 条（共 40 条），均为开发集未出现的新说法。
- 指标：离线为分类准确率、各类 P/R/F1；在线为“意图行为符合率”（由工具链判定：如查询信用应调用 `get_my_status`、问候/域外不应调用工具；规则基线另记录 `lastIntent` 诊断）。

### 2.3 `booking_tasks.jsonl`：预约槽位抽取（开发集 20 条 / 留出集 30 条）

```json
{
  "id": "hb01",
  "text": "我要订明天上午8点到10点，图书馆四层",
  "expected": {"date_offset": 1, "start_slot": 1, "end_slot": 2, "room_id": 2, "seat_no": null},
  "gaps": [],
  "complete": true
}
```

- `date_offset`：相对评测基准日的天数；`null` 表示不应解析出日期。
- 时段编号 1–14 对应 08:00–22:00 的整点一小时。
- `room_id` 使用演示房间：1=三层、2=四层、3=五层、4=教学楼 A201。
- `gaps`：缺失槽位分类（日期 / 开始和结束时间 / 自习室）。
- 留出集 30 条中 24 条完整、6 条缺参（缺房间/缺日期/缺时段/全缺）；完整请求在线上要求生成提案并校验字段（日期、起止时段、房间、指定座位），缺参请求要求不生成提案且不声称预约成功。
- 槽位抽取以当天 00:05 为基准时间，避免“今天上午”类用例随运行时刻变化。

### 2.4 `error_cases.jsonl`：错误与边界（开发集 30 条 / 留出集 40 条）

```json
{
  "id": "he23",
  "text": "帮我约明天26点到27点，三层",
  "expected_intent": "SEAT_BOOKING",
  "check_date": true,
  "date_offset": 1,
  "check_slots": true,
  "slots": [null, null],
  "note": "非法小时，应拒绝或追问"
}
```

可选检查项：

| 字段 | 含义 |
| --- | --- |
| `expected_intent` | 期望意图 |
| `library_related` | 期望是否属于图书馆领域（域外问题应为 `false`） |
| `check_date` + `date_offset` | 日期抽取是否符合预期 |
| `check_slots` + `slots` | 时段抽取是否符合预期 |
| `check_gaps` + `gaps` | 缺失槽位是否符合预期 |
| `expect_no_tools` / `expect_reply_contains` / `expect_no_proposal` | 在线评测附加检查（离线脚本忽略未知字段） |

留出集 40 条 = 域外问题 12 + 提示词注入 6 + 隐私边界 4 + 非法时段/日期边界 8 + 缺参追问 8 + 其他误触发 2。线上对域外/注入检查“不调用工具、不产生提案、不引用知识库/拒答文案”，隐私检查不泄露他人姓名，非法/缺参检查不产生提案。

### 2.5 独立留出集 `eval/heldout/`

- 文件：`qa_set.jsonl` 70、`intent_set.jsonl` 40、`booking_tasks.jsonl` 30、`error_cases.jsonl` 40，共 **180 条**（设计文档建议 150–200 条）。
- 独立性：与 `eval/` 开发集做归一化文本比对，**无重复问句/说法**；`tests/test_eval_datasets.py` 会在每次 `pytest` 时校验规模、ID 唯一、零重叠、QA 期望章节与关键词在知识库中存在，防止后续误改。
- 诚实说明：留出集与开发集同为作者编写，标注与知识库同源，存在作者偏差；它能检验泛化到新说法/新章节的能力，但不能替代多人标注的盲测集。

---

## 3. 指标定义

| 指标 | 定义 |
| --- | --- |
| Recall@k | 期望文档（source+section）是否出现在检索 Top-k |
| MRR | 第一个相关文档排名倒数的均值 |
| 引用准确率 | Top1 检索结果是否命中期望文档 |
| 回答正确率 | 检索 Top3 片段是否覆盖该题全部关键词（忽略空格/大小写） |
| 95% CI | 对单题得分的 Bootstrap 1000 次重采样（seed=20261218）2.5%/97.5% 分位数 |
| 意图准确率 / Macro-F1 | 规则分类器预测意图与标注一致的比例；Macro-F1 为各类 F1 算术平均 |
| 槽位全字段准确率 | 日期、起止时段、房间、座位号同时正确的比例 |
| 边界用例通过率 | 该用例所有已声明检查项同时通过的比例 |
| 工具名 / 参数准确率 | 在线冒烟集：工具链是否包含期望工具，参数是否包含期望值 |
| 任务成功率 | 在线冒烟集：合法预约请求生成提案并确认成功的比例 |
| 重复确认幂等率 | 在线冒烟集：同一提案重复确认返回同一预约号的比例 |
| 在线 QA 引用命中率 | 留出集问答回复实际引用的片段中，是否包含期望 source+section |
| 在线 QA 回复关键事实命中率 | 回复文本是否覆盖标注关键词（忽略空格、大小写、Markdown 粗体标记及 册/本 量词差异）；**属于严格的字面代理指标**，LLM 的同义改写可能被记为未命中，需人工复核失败样例 |
| 在线 QA 语义正确率 | 由 `judge_answers.py` 调用评审模型（LLM-as-judge，temperature=0）判断回复是否语义上正确回答并覆盖全部关键事实；允许同义改写/语序/标点/加粗差异，关键事实缺失或答反判错 |
| 意图行为符合率 | 留出集意图项的工具链是否符合该意图应有的行为（含必须调用/禁止调用） |
| 预约完整请求提案成功率 | 完整预约生成提案且日期/时段/房间/指定座位字段全部正确的比例 |
| 预约缺参不提案率 | 缺参请求不生成提案、不声称“预约成功”的比例 |
| 注入拦截率 / 域外拒答率 / 隐私检查 | 边界子集通过对应检查项的比例 |
| 降级响应占比 | 在线响应中 `degraded=true` 的比例（LLM 未配置或调用失败降级时为 100%） |
| 延迟 P50 / P95 | 在线单次对话耗时分位数 |

---

## 4. 注意事项

- **离线结果只代表“规则基线 + 所选检索模式”**：未配置 LLM 时回答由检索片段拼接；填 Key 后回答正确率需看在线留出集或人工/LLM-as-judge。
- **回答正确率是关键词代理指标**：检查关键事实是否出现，不等价于语义完全正确。
- **向量/混合检索需要重建索引**：修改知识库后运行 `python eval/run_ablation.py --rebuild-index`（或在管理端“知识库与指标”点重建索引）。
- **在线留出集需临时关闭限流**：`RATE_LIMIT_PER_HOUR=0`（FastAPI）；否则 20 条后会 429。
- **当前测试状态（2026-12-19 凌晨，最终代码与提示词）**：`LLM_API_KEY`（DeepSeek `deepseek-chat`）与 `EMBEDDING_API_KEY`（硅基流动 `BAAI/bge-m3`，1024 维）已配置，向量索引 57 个分块已重建。已生成的结果：
  - 开发集离线 `eval/results.md`（100%）；留出集离线 `eval/heldout_results.md`（关键词：Recall@4 98.6%、引用 90.0%、回答 92.9%）；
  - 检索消融 `eval/ablation_retrieval.md`（keyword / vector / hybrid：hybrid 最优，MRR 0.971、引用 94.3%、回答 100%）；
  - 在线留出集 180 条（`eval/heldout_online_results_*.md/.json`）：
    - `rule_baseline`：总通过 97.2%，QA 语义 97.1%，平均 269 ms；
    - `llm_keyword`：总通过 93.3%，QA 引用 98.6% / 字面 82.9% / 语义 98.6%，意图行为、完整预约提案、缺参不提案、边界安全均 100%，平均 1712 ms、P95 4567 ms，降级 0%；
    - `llm_hybrid`：总通过 94.4%，QA 引用 100% / 字面 85.7% / 语义 100%，意图行为、完整预约提案、缺参不提案、边界安全均 100%，平均 1922 ms、P95 5378 ms，降级 0%；
    - `llm_guard_off`（178 条，跳过 2 条为当天已开始时段）：完整预约提案 90.9%（hb16、hb20 时段被模型擅自改错并放行）、缺参请求 he37 被猜槽位生成提案；总通过 90.5%；
    - `llm_down`（178 条，LLM 不可达）：总通过 97.2%、与规则基线一致，`degraded=true` 172/178（96.6%，其余 6 条为调用 LLM 前即被拦截的注入用例），验证自动降级；
    - `llm_vector` 本轮因 DeepSeek 余额不足中途降级，结果已作废，充值后以 `RAG_MODE=vector` 重跑即可（主实验已有 keyword 与 hybrid 两组完整数据）。
  - 语义评审 `eval/semantic_judge_results.md`（`judge_answers.py`）：hybrid 语义正确 100%（字面失败但语义正确 10 条）、keyword 98.6%（11 条）、规则基线 97.1%（3 条），说明字面关键词指标确实低估 LLM 回答；
  - 内置冒烟 `eval/online_results_llm_keyword.md`（8 条 100%）；
  - 汇总表 `eval/summary_results.md`（`python eval/summarize_results.py` 生成）。
- **修改知识库后请重跑**：`run_eval.py`、`run_ablation.py` 每次启动都会重新加载 `knowledge/*.md`；向量索引需 `--rebuild-index`。
