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
