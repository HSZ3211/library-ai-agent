100 线程抢同一座位

- 日期：2027-01-02
- 项目：library-backend（Spring Boot 2.7 + MyBatis + MySQL 8，库 `library`）
- 测试类：`src/test/java/com/example/library/service/ReservationConcurrencyTest.java` ▸ `hundredThreadsCompeteForSameSeat`
- 测试环境：Windows 11 / JDK 21 / MySQL 8（localhost:3306）/ Hikari `maximum-pool-size=100`（改动前 20）
- 输入：100 个临时用户（id 9001~9100），`CountDownLatch` 同时起跑，`ReservationService.create` 预约同一座位（room 1 / A01）+4 天 9-10 时段
- 预期：1 成功；99 个 `BizException(40902 SEAT_CONFLICT)`；无其他异常；`seat_reservation_slot` 2 行、`seat_reservation` 1 条
- 实际：`[W2-1] threads=100 ok=1 conflict=99 unexpected=0 elapsedMs=1633`；单测 7.413s；`Tests run: 1, Failures: 0, Errors: 0`；`BUILD SUCCESS`
- 原始日志：
## W2-2 并发重复确认同一提案（接口幂等）

- 日期：2027-01-02
- 测试类：`src/test/java/com/example/library/service/ProposalConfirmIdempotencyTest.java` ▸ `concurrentConfirmSameProposalCreatesOnlyOneReservation`
- 测试环境：同上（MySQL 8 / Hikari `maximum-pool-size=100`）
- 输入：用户 1（张小明）创建 1 个提案（room 1 / A01 / +4 天 / 9-10 时段），10 个线程经 `CountDownLatch` 同时调用 `AgentService.confirmProposal(同一 proposalId, 同一 userId)`
- 预期：10 个请求全部成功且返回同一个 `reservationId`；`seat_reservation` 1 条、`seat_reservation_slot` 2 行；提案状态 `CONFIRMED` 且 `reservation_id` 非空
- 实际：`[W2-2] threads=10 ok=10 distinctReservationIds=1 unexpected=0 elapsedMs=72 ids=[402] unexpectedDetail=[]`；单测 6.534s；`Tests run: 1, Failures: 0, Errors: 0`；`BUILD SUCCESS`
- 结论：同一提案的并发确认由 `AgentProposalMapper.findForUpdate`（`SELECT ... FOR UPDATE`，加排他锁）串行化；第 1 个线程写入 `CONFIRMED + reservation_id`，其余 9 个读到 `CONFIRMED` 直接返回已有预约（幂等），只产生 1 条预约。`FOR UPDATE` 是幂等的前提（去掉后 10 个都读到 `PENDING`，9 个会撞唯一索引并被记成 `CONFLICT`）。
- 改进措施：幂等（重复请求结果一致）不等于“只有 1 个成功”；行锁解决“同一提案排队”，唯一索引解决“不同提案抢同一座位”。

## W2-3 越权探测自动化（权限隔离）

- 日期：2027-01-02
- 项目：library-backend（Spring Boot 2.7 + MyBatis + MySQL 8，库 `library`）
- 测试类：`src/test/java/com/example/library/controller/AuthorizationProbeTest.java` ▸ `allAuthorizationProbesPass`（MockMvc 模拟 HTTP，不起真实服务器）
- 测试环境：同上
- 输入：造一条学生 1（2023001）的 `PENDING` 预约（room 1 / A01 / +4 天 / 9-10 时段）；用登录接口拿学生 1、学生 2（2023002）、管理员（admin）三个 token；依次发 10 个探测请求
- 预期 / 实际（`[W2-3] probes=10 passed=10`）：
  1. 无 token `GET /api/reservations/my` → 401 / 40100（`AuthInterceptor` 拦截）
  2. 学生 token `GET /api/admin/users` → 403 / 40300（`@RequireRole` 角色校验）
  3. 无 `X-Internal-Token` `GET /internal/agent/rooms` → 401 / 40100（`InternalTokenInterceptor`）
  4. 错误 `X-Internal-Token` `GET /internal/agent/rooms` → 401 / 40100
  5. 学生 2 取消学生 1 的预约 → 404 / 40400（`findByIdAndUser` 同时限定 id + user_id，防 IDOR）
  6. 学生 token 调管理端取消 `/api/admin/reservations/{id}/cancel` → 403 / 40300（角色隔离）
  7. 管理员 token `POST /api/agent/chat` → 403 / 40300（小渡仅对学生开放）
  8. `POST /api/reservations/{id}/cancel`（应为 PUT）→ 405 / 40500（不是 500）
  9. 属主取消自己的预约 → 200 / 0
  10. 同一预约再取消 → 409 / 40906（状态机 `STATE_INVALID`）
- 单测耗时 6.453s；`Tests run: 1, Failures: 0, Errors: 0`；`BUILD SUCCESS`
- 结论：手册 01 §0.1 的 8 项手工实测已固化成 `mvn test` 可重复执行的自动化用例；鉴权/角色/数据归属/内部令牌/方法校验五层都生效。
- 改进措施：MockMvc 走的是拦截器 + 控制器 + 全局异常处理完整链路，但不经过真实 Tomcat/网络；如需对运行中的服务冒烟可另加 curl 脚本（可选）。本用例也覆盖了 W2-6 的一部分（MockMvc 接口测试）。
