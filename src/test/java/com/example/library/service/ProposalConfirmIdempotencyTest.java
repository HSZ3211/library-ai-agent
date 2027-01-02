package com.example.library.service;

import com.example.library.common.BizException;          // 业务异常（带错误码）
import com.example.library.config.TimeConfig;           // 时区配置
import com.example.library.dto.ProposalCreateDTO;       // 创建提案的请求参数
import com.example.library.vo.ProposalVO;               // 提案返回对象
import com.example.library.vo.ReservationVO;            // 预约返回对象
import org.junit.jupiter.api.Test;                      // JUnit 测试注解
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest; // 启动整个 Spring 容器跑集成测试
import org.springframework.jdbc.core.JdbcTemplate;     // 直接执行 SQL 的工具

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.HashSet;                               // 用 Set 去重，统计有几个不同的预约 id
import java.util.List;
import java.util.Set;
import java.util.concurrent.CountDownLatch;             // 倒计时门闩：当发令枪
import java.util.concurrent.ExecutorService;            // 线程池
import java.util.concurrent.Executors;
import java.util.concurrent.Future;                     // 异步任务的结果
import java.util.concurrent.TimeUnit;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * W2-2 并发重复确认同一提案：只产生 1 条预约（接口幂等）。
 * 10 个线程同时确认同一个用户的同一个提案，期望：
 * - 10 个请求全部成功，返回同一个预约 id（幂等 = 重复请求结果一致，不重复占座）
 * - 数据库 seat_reservation 1 条、seat_reservation_slot 2 行
 * - 提案状态 CONFIRMED 且 reservation_id 有值
 */
@SpringBootTest                                           // 启动 Spring 容器 + 连 MySQL
class ProposalConfirmIdempotencyTest {

    private static final long USER_A = 1L;                // 演示用户 id=1（张小明）
    private static final int THREADS = 10;                // 并发线程数

    @Autowired private AgentService agentService;         // 提案/确认相关的服务
    @Autowired private JdbcTemplate jdbc;                 // 直接查库做断言

    @Test
    void concurrentConfirmSameProposalCreatesOnlyOneReservation() throws Exception {
        Long roomId = 1L;                                 // 房间 id=1
        Long seatId = jdbc.queryForObject(                // 查 A01 座位的 id
                "SELECT id FROM seat WHERE room_id = ? AND seat_no = 'A01'", Long.class, roomId);
        LocalDate date = LocalDate.now(TimeConfig.ZONE).plusDays(4); // 4 天后的日期（避开种子数据）

        cleanup(date, seatId);                            // 先把可能残留的测试数据清掉
        try {
            ProposalCreateDTO dto = new ProposalCreateDTO(); // 构造“创建提案”的参数
            dto.setRoomId(roomId);
            dto.setSeatId(seatId);
            dto.setDate(date);
            dto.setStartSlot(9);                          // 第 9 时段开始
            dto.setEndSlot(10);                           // 第 10 时段结束（占 9、10 两行）
            ProposalVO proposal = agentService.createProposal(USER_A, dto); // 只创建一个提案
            String proposalId = proposal.getProposalId(); // 拿到提案 id（10 个线程都确认它）

            ExecutorService pool = Executors.newFixedThreadPool(THREADS); // 10 个线程的线程池
            CountDownLatch ready = new CountDownLatch(THREADS);          // 等 10 个线程都准备好
            CountDownLatch go = new CountDownLatch(1);                   // 发令枪：countDown 后一起冲
            List<Future<String>> futures = new ArrayList<>();            // 收集每个线程的结果
            for (int i = 0; i < THREADS; i++) {
                futures.add(pool.submit(() -> {           // 提交一个任务到线程池
                    ready.countDown();                    // 报告“我准备好了”
                    try {
                        go.await(10, TimeUnit.SECONDS);   // 等发令枪响（最多等 10 秒）
                        ReservationVO vo = agentService.confirmProposal(proposalId, USER_A); // 确认同一个提案
                        return "OK:" + vo.getId();        // 成功：记录返回的预约 id
                    } catch (BizException e) {            // 业务异常：记录错误码（例如 40902）
                        return "BIZ:" + e.getCode();
                    } catch (Throwable t) {               // 其他异常：记录类名和消息（算 unexpected）
                        return "ERR:" + t.getClass().getSimpleName() + ":" + t.getMessage();
                    }
                }));
            }
            assertTrue(ready.await(10, TimeUnit.SECONDS), "线程未就绪"); // 确保 10 个线程都已就位
            long startMs = System.currentTimeMillis();        // 计时开始
            go.countDown();                                   // 枪响：10 个线程同时确认

            int ok = 0;                                       // 成功计数
            Set<String> ids = new HashSet<>();                // 去重后的预约 id 集合
            List<String> unexpected = new ArrayList<>();      // 非预期结果列表
            for (Future<String> f : futures) {
                String r = f.get(30, TimeUnit.SECONDS);       // 等每个线程结果（最多 30 秒）
                if (r.startsWith("OK:")) {                    // 成功
                    ok++;
                    ids.add(r.substring(3));                  // 取 "OK:" 后面的预约 id
                } else {
                    unexpected.add(r);                        // 业务失败或异常都先记下来
                }
            }
            long elapsedMs = System.currentTimeMillis() - startMs; // 计时结束
            pool.shutdownNow();                               // 关闭线程池
            // 打印本实验的关键数据（写进实验报告用）
            System.out.println("[W2-2] threads=" + THREADS + " ok=" + ok + " distinctReservationIds=" + ids.size()
                    + " unexpected=" + unexpected.size() + " elapsedMs=" + elapsedMs
                    + " ids=" + ids + " unexpectedDetail=" + unexpected);

            assertEquals(THREADS, ok, "所有并发确认都应成功返回同一个预约（幂等）；异常: " + unexpected);
            assertEquals(1, ids.size(), "所有线程应返回同一个 reservationId；实际: " + ids);
            assertTrue(unexpected.isEmpty(), "出现非预期异常: " + unexpected);

            int reservations = jdbc.queryForObject(           // 查这天的预约条数
                    "SELECT COUNT(*) FROM seat_reservation WHERE seat_id = ? AND reserve_date = ?",
                    Integer.class, seatId, date);
            int slots = jdbc.queryForObject(                  // 查这天的时段占用行数
                    "SELECT COUNT(*) FROM seat_reservation_slot WHERE seat_id = ? AND reserve_date = ?",
                    Integer.class, seatId, date);
            assertEquals(1, reservations, "只应产生 1 条预约");
            assertEquals(2, slots, "9-10 时段应只有 2 行占用");

            String status = jdbc.queryForObject(              // 提案状态
                    "SELECT status FROM agent_proposal WHERE id = ?", String.class, proposalId);
            Long reservationId = jdbc.queryForObject(         // 提案上记录的预约 id
                    "SELECT reservation_id FROM agent_proposal WHERE id = ?", Long.class, proposalId);
            assertEquals("CONFIRMED", status, "提案应为 CONFIRMED");
            assertNotNull(reservationId, "提案应记录 reservation_id");
            assertEquals(1, jdbc.queryForObject(              // 该用户当天只有 1 条预约
                    "SELECT COUNT(*) FROM seat_reservation WHERE user_id = ? AND reserve_date = ?",
                    Integer.class, USER_A, date), "该用户当天只应有 1 条预约");
        } finally {
            cleanup(date, seatId);                            // 无论成功失败都清理测试数据
        }
    }

    /** 清理测试数据：先删消息，再删时段、预约、提案 */
    private void cleanup(LocalDate date, Long seatId) {
        jdbc.update("DELETE FROM message WHERE user_id = ? AND type = 'SEAT' AND biz_id IN "
                + "(SELECT id FROM seat_reservation WHERE user_id = ? AND reserve_date = ?)", USER_A, USER_A, date);
        jdbc.update("DELETE FROM seat_reservation_slot WHERE seat_id = ? AND reserve_date = ?", seatId, date);
        jdbc.update("DELETE FROM seat_reservation WHERE user_id = ? AND reserve_date = ?", USER_A, date);
        jdbc.update("DELETE FROM agent_proposal WHERE user_id = ? AND reserve_date = ?", USER_A, date);
    }
}