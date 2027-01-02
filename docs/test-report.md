100 线程抢同一座位

- 日期：2027-01-02
- 项目：library-backend（Spring Boot 2.7 + MyBatis + MySQL 8，库 `library`）
- 测试类：`src/test/java/com/example/library/service/ReservationConcurrencyTest.java` ▸ `hundredThreadsCompeteForSameSeat`
- 测试环境：Windows 11 / JDK 21 / MySQL 8（localhost:3306）/ Hikari `maximum-pool-size=100`（改动前 20）
- 输入：100 个临时用户（id 9001~9100），`CountDownLatch` 同时起跑，`ReservationService.create` 预约同一座位（room 1 / A01）+4 天 9-10 时段
- 预期：1 成功；99 个 `BizException(40902 SEAT_CONFLICT)`；无其他异常；`seat_reservation_slot` 2 行、`seat_reservation` 1 条
- 实际：`[W2-1] threads=100 ok=1 conflict=99 unexpected=0 elapsedMs=1633`；单测 7.413s；`Tests run: 1, Failures: 0, Errors: 0`；`BUILD SUCCESS`
- 原始日志：