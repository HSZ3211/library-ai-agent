# 静读图书馆：借阅与自习空间预约系统（含 AI Agent）

一个可直接运行的图书馆业务演示系统：图书借阅、座位预约、信用分、违约处理、消息通知、运营看板，以及基于 RAG 与工具调用的中文智能馆员「小渡」。

## 1. 技术架构

```
library-frontend (Vue 3 + Vite + Element Plus + Pinia + ECharts)
        │  /api  (JWT)
        ▼
library-backend (Spring Boot 2.7 + MyBatis + H2/MySQL)
        │  /internal/agent/*  (X-Internal-Token)
        ▼
library-ai (FastAPI + 关键词/向量检索 + 规则 Agent + 可选 LLM 工具调用)
```

- **业务校验全部在后端**：AI 只查询与生成“待确认提案”，确认动作走后端 `ReservationService`，避免 Agent 越权占座。
- **提案制预约**：提案 10 分钟过期；座位冲突时返回最多 3 个备选；确认接口幂等。
- **可降级的双模式 Agent**：未配置 `LLM_API_KEY` 时使用确定性规则意图/槽位 + 关键词检索（本仓库默认，离线可演示）；配置后启用 OpenAI 兼容的 function-calling 工具循环，模型不可用时自动降级到规则模式。
- **取消预约不交给小渡直接写库**：小渡只解释规则并引导到“我的预约”页面二次确认，避免一句话误取消。
- **RAG 规则问答**：知识库为 `library-ai/knowledge/*.md`，返回来源章节引用；未检索到上下文时拒答。可选 Embedding + Chroma 向量检索。借阅、读者证/校园卡、阅览区与违章管理、开放时间等馆规已按《马鞍山学院图书馆读者管理办法》和《马鞍山学院图书馆开放时间》整理；Word 中未涉及的信用分、座位预约等规则保持原样。
- **可观测**：每次工具调用写入 `agent_action_log`，包含 traceId、请求/响应、耗时与成功率，管理端可直接查看。

## 2. 目录

| 目录 | 说明 |
| --- | --- |
| `src/main/java/com/example/library` | Spring Boot 后端 |
| `src/main/resources/db/schema-h2.sql`、`data-h2.sql` | 默认 H2 演示库 |
| `src/main/resources/db/schema-mysql.sql`、`data-mysql.sql` | MySQL 建表与演示数据 |
| `src/main/resources/application-mysql.yml` | MySQL profile |
| `sql/library.sql` | MySQL 一键初始化脚本（建库 + 建表 + 演示数据） |
| `library-ai/` | FastAPI Agent、RAG 与知识库 |
| `library-ai/eval/` | 离线评测集、脚本与结果报告 |
| `library-frontend/` | Vue 3 前端 |
| `图书馆借阅与自习空间预约系统（含AI Agent）-完整版开发文档.md` | 原始设计文档 |

## 3. 环境要求

- JDK 11+（已在 JDK 21 下编译运行）
- Maven 3.8+
- Node.js 18+ / npm
- Python 3.10+
- MySQL 8（可选，默认使用内存 H2）

## 4. 启动

### 4.1 后端（8080）

```bash
cd D:/ide/ee/book
mvn spring-boot:run
# 或打包运行
mvn -DskipTests package
java -jar target/library-backend-1.0.0.jar
```

IDE 中请运行主类 `com.example.library.LibraryApplication`（共享运行配置名为
`LibraryApplication`）。项目使用 Maven，早期模板遗留的 Gradle 构建和
`com.itheima.book.BookApplication` 已移除。若启动提示 8080 被占用，先停止已在运行的
后端进程。

健康检查：`GET http://localhost:8080/api/health`

### 4.2 AI 服务（8000）

```bash
cd D:/ide/ee/book/library-ai
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

健康检查：`GET http://127.0.0.1:8000/health`（返回知识分块数量）。

配置见 `library-ai/.env`（本地开发默认值，API Key 留空）与 `.env.example`：

- `SPRING_BOOT_BASE_URL`（兼容旧名 `JAVA_BASE_URL`）：后端地址，默认 `http://127.0.0.1:8080`
- `INTERNAL_TOKEN`：必须与后端 `library.ai.internal-token` 一致（默认值两边已对齐）
- `LLM_*`：可选 OpenAI 兼容接口；留空时使用确定性规则 Agent 与关键词检索，系统仍可完整运行；填入 `LLM_API_KEY` 后启用 function-calling 工具调用模式
- `EMBEDDING_*`：可选向量检索；留空时使用本地关键词检索
- `ENABLE_P1_TOOLS`：是否开放 `search_books` / `get_my_borrows`（默认 `true`）
- `PROPOSAL_GUARD`：确定性预约参数护栏开关（默认 `true`；仅护栏消融实验设为 `false`）

运行 AI 层测试（123 条，不依赖 Java 与外部 API）：

```bash
cd library-ai
python -m pytest -q
```

### 4.3 前端（5173）

```bash
cd D:/ide/ee/book/library-frontend
npm install
npm run dev
```

打开 `http://localhost:5173`。Vite 已将 `/api` 代理到 `http://localhost:8080`。

生产构建：`npm run build`，产物在 `library-frontend/dist`。

## 5. 演示账号

密码均为 `123456`。

| 账号 | 角色 | 说明 |
| --- | --- | --- |
| `2023001` | 学生 | 信用 100，正常借阅/预约 |
| `2023002` | 学生 | 信用 55，演示低信用拦截 |
| `2023003` | 学生（研究生） | 信用 78，存在逾期记录（研究生：90 天借期、文学类 5 册） |
| `2023004` | 学生（研究生） | 信用 100，研究生读者，演示 90 天借期与文学类 5 册限额 |
| `lib01` | 馆员（教职工） | 图书、借阅、预约、违约处理 |
| `admin` | 管理员 | 全部权限、用户管理、房间管理、任务执行 |

## 6. 核心规则

- 借阅册数与借期按读者类型（`sys_user.reader_type`）：本科生最多 10 册（文学类最多 3 册）、借期 30 天；研究生和教职工最多 20 册（文学类最多 5 册）、借期 90 天，文学类图书借期 30 天。
- 续借期限 30 天，须在到期前 10 天内办理，文学类图书不得续借；信用分低于 60 分暂停借阅与预约。
- 超期占用费 0.10 元/天/本，单本累计不超过书价（未维护书价时兜底封顶 20 元）；学生读者欠款达 1 元、教职工读者达 5 元时自动锁定借阅权限，缴清欠款后恢复。
- 可预约今天起 7 天，每天 14 个整点时段（08:00–22:00），单次最多连续 4 段；**当天已开始的时段不可预约**（开始后签到窗口只有 30 分钟）。
- 每人每天最多 2 次预约、合计 6 个时段；同一座位同一时段唯一。
- 开始后 30 分钟内签到；未签到判定爽约并扣 10 分。
- 逾期每天扣 2 分（归还前每日任务按天扣，归还时结算差额）、单次最多 20 分；按时归还/签到 +1 分，每日正向加分最多 +2 分；信用分范围 0–100。

## 7. 小渡（AI Agent）能力

支持意图：规则问答、信用/借阅/预约查询、图书检索、空位查询、座位预约（提案）、取消规则咨询、问候。

- 规则问答：借期、续借、罚金、信用、预约规则、代约等（带引用）
- 个人查询：信用与借阅上限、我的预约、我的借阅、图书检索
- 空位查询：只调用 `list_rooms` / `get_seat_map`，不生成提案、不写库
- 预约：多轮补齐日期/时段/房间，查询座位图，生成待确认提案（含备选座位）
- 取消：小渡**不直接取消**，统一引导到“我的预约”页面二次确认（开始前可自行取消，开始后联系馆员）
- 可靠性护栏（LLM 模式）：规则解析出的日期/时段会作为确定性校验——模型调用 `propose_reservation` 时若时段非法、槽位不全或擅自改动用户要求的时段，工具层直接拦截并把修正要求回填给模型；提案仍须在卡片确认后才生效

可用工具：`get_my_status`、`list_rooms`、`get_seat_map`、`get_my_reservations`、`propose_reservation`（P1 可开关：`get_my_borrows`、`search_books`）。AI 层没有取消/借还写操作工具。

示例：

1. “借书能借多久？”
2. “我的信用分为何被扣？”
3. “帮我约明天下午2点到4点” → 追问房间 → “图书馆三层” → 点击卡片确认。
4. “取消预约有什么规则？” → 返回规则与引用，不触发任何写操作。

### 7.1 离线评测

`library-ai/eval/` 提供不依赖 Java、FastAPI 与大模型的可复现评测：

```bash
cd library-ai
python eval/run_eval.py
```

评测集包括开发集 154 条（规则问答 44、意图 60、预约槽位 20、错误边界 30）与
独立留出集 180 条（`eval/heldout/`：规则问答 70、意图 40、预约槽位 30、错误边界 40，
与开发集无重复问句）。离线报告输出 `eval/results.md`、`eval/heldout_results.md` 及对应 JSON，
指标覆盖 Recall@1/3/4、MRR、引用准确率、回答正确率、意图准确率/Macro-F1、槽位全字段
准确率、边界用例通过率。**未配置 Key 时该报告只代表“规则基线 + 关键词检索”配置。**

检索消融（论文第 5 章）对比关键词 / 向量 / 混合检索（RRF），并给出 Bootstrap 95% 置信区间：

```bash
cd library-ai
python eval/run_ablation.py --dataset heldout --rebuild-index   # 向量/混合需 EMBEDDING_API_KEY + chromadb
```

输出 `eval/ablation_retrieval.md` / `.json`（未配置 Embedding 时将跳过向量/混合并在报告中说明）。

服务启动后可运行在线端到端评测，检查工具名/参数、提案确认、低信用拦截与平均延迟；
`--dataset heldout` 会在 180 条留出集上评估工具调用、提案字段、边界安全与延迟：

```bash
cd library-ai
python eval/run_online_eval.py                                    # 内置 8 条冒烟（outputs eval/online_results.*）
python eval/run_online_eval.py --dataset heldout --config-name llm_keyword \
  --out eval/heldout_online_results_llm_keyword.md --json eval/heldout_online_results_llm_keyword.json
```

另有 `eval/judge_answers.py`（LLM-as-judge 评审 QA 语义正确性）、`PROPOSAL_GUARD=false` 护栏消融、
`LLM_BASE_URL` 不可达的故障降级实验；完整命令见 `library-ai/eval/README.md` 第 1.4 节。

运行留出集前需临时把 FastAPI 的 `RATE_LIMIT_PER_HOUR` 设为 0（默认 20 次/小时/用户）。
已完成的在线留出集实验（180 条）：
- `rule_baseline`（Key 为空，全量 `degraded=true`）总通过率 97.2%、QA 语义正确率 97.1%、平均 269 ms；
- `llm_keyword` 总通过率 93.3%，QA 引用命中 98.6% / 字面关键事实 82.9% / **语义正确率 98.6%**，意图行为、完整预约提案、缺参不提案、边界安全均 100%，平均 1712 ms；
- `llm_hybrid`（最终配置）总通过率 94.4%，QA 引用命中 100% / 字面 85.7% / **语义正确率 100%**，意图行为、完整预约提案、缺参不提案、边界安全均 100%，平均 1922 ms、P95 5378 ms；
- 护栏消融 `llm_guard_off`（`PROPOSAL_GUARD=false`）：完整预约提案降到 90.9%，模型擅自改时段（hb16、hb20）被直接放行、缺参请求 he37 被猜槽位生成提案；
- 故障降级 `llm_down`（`LLM_BASE_URL` 不可达）：总通过率 97.2%，与规则基线一致，172/178 条 `degraded=true`（其余 6 条为调用 LLM 前即被拦截的注入用例）；
- `llm_vector` 本轮因 DeepSeek 余额不足中途降级已作废，充值后按 `eval/README.md` §1.4 补跑。

QA 语义正确率由 `eval/judge_answers.py`（LLM-as-judge）给出：hybrid 100%、keyword 98.6%、规则基线 97.1%；
它证明字面关键词指标（82.9%/85.7%）低估了 LLM 的同义改写（如“累计不超过该书书价”）。
检索消融 `eval/ablation_retrieval.md` 显示 hybrid（RRF）最优（MRR 0.971、引用 94.3%、回答 100%）。
汇总表见 `library-ai/eval/summary_results.md`，语义评审见 `library-ai/eval/semantic_judge_results.md`，口径见 `library-ai/eval/README.md`。

## 8. 管理端

- 数据看板：借阅趋势、座位使用率、时段热度、AI 工具成功率、定时任务手动执行。
- 图书管理：书目 CRUD、上下架、副本增删与启停。
- 借阅管理：柜台代借、归还、续借、罚金缴清/免除。
- 自习室管理（管理员）：房间 CRUD、座位生成、启停。
- 预约监控：按日期/房间/状态查询，强制取消。
- 用户管理（管理员）：启停账号、重置密码、信用分人工调整。
- 违约处理：核实并结案，自动通知读者。
- 知识库与指标：RAG 分块浏览、重建索引、工具调用日志与 JSON 明细。

## 9. 使用 MySQL

### 9.1 一键初始化（推荐）

`sql/library.sql` 已合并建库、建表和演示数据，直接执行即可：

```bash
mysql -uroot -p < sql/library.sql
```

脚本会创建 `library` 数据库（utf8mb4），并重建同名业务表，**仅用于演示/开发环境**。
执行后可用 `SHOW TABLES FROM library;` 验证。

### 9.2 以 MySQL profile 启动

```bash
# 默认保留已有数据；如需重建演示数据，追加 --SQL_INIT_MODE=always
java -jar target/library-backend-1.0.0.jar --spring.profiles.active=mysql \
  --MYSQL_HOST=localhost --MYSQL_USER=root --MYSQL_PASSWORD=root
```

`SQL_INIT_MODE` 默认为 `never`（保留已有数据）；需要在启动时重建演示库时设为 `always`。也可手动初始化：

```bash
mysql -uroot -p library < src/main/resources/db/schema-mysql.sql
mysql -uroot -p library < src/main/resources/db/data-mysql.sql
```

## 10. 可配置项

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `AI_BASE_URL` | `http://127.0.0.1:8000` | AI 服务地址 |
| `AI_INTERNAL_TOKEN` | 内置开发令牌 | Java ↔ AI 内部鉴权 |
| `JWT_SECRET` | 内置开发密钥 | JWT 签名 |
| `MYSQL_HOST/PORT/DATABASE/USER/PASSWORD` | localhost/3306/library/root/root | MySQL 连接 |
| `SQL_INIT_MODE` | `never` | MySQL profile 是否自动初始化（`always` 会 DROP 并重建） |
| `LLM_ENABLED` / `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` | 关闭 | 可选大模型增强 |

## 11. 安全边界（演示配置，生产环境必须修改）

本项目按“课程/毕设演示”配置，默认值仅用于本机运行：

- `library.jwt.secret` 与 `library.ai.internal-token` 在 `application.yml` 中有内置默认值，生产环境必须通过 `JWT_SECRET`、`AI_INTERNAL_TOKEN` 环境变量覆盖为随机长密钥；
- 演示账号密码统一为 `123456`，管理端“重置密码”也重置为 `123456`，且没有登录失败锁定/验证码；生产环境需接入统一认证并强制改密；
- CORS 允许 `localhost` 任意端口，仅供 Vite 开发服务器使用；
- 前端 JWT 存在 `localStorage`，接口 8 小时过期；
- 内部接口 `/internal/agent/**` 依赖 `X-Internal-Token` + 网关隔离，不应直接暴露公网；
- AI 服务仅接受学生角色调用，且不提供取消、借还等写操作工具；所有业务写入仍由 Spring Boot 校验与落库；
- 借阅规则已与知识库中的《马鞍山学院图书馆读者管理办法》馆规对齐（读者类型、册数/借期、续借 30 天与 10 天窗口、超期占用费 0.1 元/天且不超过书价、欠款锁定阈值）。办法中的**图书预约（每次最多 3 册、回馆保留 5 天）、寒暑假到期自动顺延、违章冻结借阅权限、催还/到期提醒邮件**目前只在知识库中作为问答内容，尚未在后端实现；`reader_type` 目前在演示数据中维护（本科生/研究生/教职工），管理端未提供修改入口。
- 知识库文案中的催还/到期提醒邮件与“最近 30 天信用流水”目前未完全落地（无邮件提醒/到期提醒定时任务，信用流水接口返回全部记录），演示时以代码实际行为为准，后续需补齐实现或同步修订知识文档。

## 12. 已知边界

- H2 为内存库，重启后演示数据恢复初始状态。
- 关键词检索已内置领域同义词扩展；向量检索（Chroma + Embedding）代码已接入但默认未启用，需配置 `EMBEDDING_API_KEY` 后通过管理端“重建知识库索引”或 `python eval/run_ablation.py --rebuild-index` 生效；`RAG_MODE=auto|keyword|vector|hybrid` 可切换检索模式（`hybrid` 为关键词+向量 RRF 融合）。
- 多轮会话状态默认保存在 AI 服务进程内（TTL 2 小时），重启或多 worker 部署时会丢失；Java 侧仍持久化完整消息记录。
- 流式对话目前是“后端生成完整回复后按 4 字/20ms 分片下发”（不是 token 级流式），改善的是呈现节奏而非首字延迟；LLM 客户端复用连接并对单次调用失败重试 1 次后仍失败才降级。
- 前端 ECharts 已改为按需引入；Element Plus 仍为整包引入，首屏 chunk 较大。
- Playwright 冒烟脚本（`library-frontend/e2e/smoke.spec.js`）已提供，但运行前需安装 `@playwright/test` 与 Chromium。

## 13. 测试与验收

| 层 | 命令 | 用例 |
| --- | --- | --- |
| 后端集成测试（H2） | `mvn test` | 21 条：预约限额/重叠/当天已开始时段拒绝、20 线程抢同一座位、提案幂等与过期、爽约扣 10、信用 +2/日上限、逾期每日扣分与 20 分封顶、逾期归还与书价封顶、读者类型借阅上限/借期、续借 10 天窗口与文学类禁借、欠款锁定阈值、健康检查 |
| AI 服务测试 | `cd library-ai && python -m pytest -q` | 123 条：意图/槽位/检索/Mock 工具与提案/限流/取消与注入守卫/LLM 循环护栏与重试/规则一致性 |
| 离线评测（规则基线） | `cd library-ai && python eval/run_eval.py` | 154 条评测集（QA 44/意图 60/槽位 20/边界 30）→ `eval/results.md` |
| 在线端到端评测 | 启动 Java + FastAPI 后 `cd library-ai && python eval/run_online_eval.py` | 8 条：查询、空位、取消规则/引导、提案+确认幂等、低信用拦截、P50/P95 延迟 |
| 前端构建 | `cd library-frontend && npm run build` | Vite 生产构建 |
| 前端冒烟（可选） | `npm i -D @playwright/test && npx playwright install chromium && npm run test:e2e` | 登录 → AI 提案 → 确认 → 我的预约 → 取消 |
