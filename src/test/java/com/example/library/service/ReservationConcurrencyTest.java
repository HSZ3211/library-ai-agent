package com.example.library.service;

import com.example.library.common.BizException;
import com.example.library.config.TimeConfig;
import com.example.library.dto.ReservationCreateDTO;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * 并发抢座：100 个用户同时预约同一座位同一时段，只能有 1 人成功，
 * 其余 99 人必须得到 SEAT_CONFLICT（不会超卖，也不会泄露 500 异常）。
 */
@SpringBootTest
class ReservationConcurrencyTest {

    private static final int THREADS = 100;
    private static final long USER_ID_BASE = 9000L;

    @Autowired private ReservationService reservationService;
    @Autowired private JdbcTemplate jdbc;

    @Test
    void hundredThreadsCompeteForSameSeat() throws Exception {
        LocalDate date = LocalDate.now(TimeConfig.ZONE).plusDays(4);
        Long roomId = 1L;
        Long seatId = jdbc.queryForObject(
                "SELECT id FROM seat WHERE room_id = ? AND seat_no = 'A01'", Long.class, roomId);

        cleanup(date, seatId);
        try {
            for (int i = 1; i <= THREADS; i++) {
                long userId = USER_ID_BASE + i;
                jdbc.update("INSERT INTO sys_user (id, user_no, password, real_name, role, credit_score, status) " +
                                "VALUES (?, ?, 'x', ?, 'STUDENT', 100, 1)",
                        userId, "race_" + userId, "并发测试" + i);
            }

            ExecutorService pool = Executors.newFixedThreadPool(THREADS);
            CountDownLatch ready = new CountDownLatch(THREADS);
            CountDownLatch go = new CountDownLatch(1);
            List<Future<String>> futures = new ArrayList<>();
            for (int i = 1; i <= THREADS; i++) {
                final long userId = USER_ID_BASE + i;
                futures.add(pool.submit(() -> {
                    ready.countDown();
                    try {
                        go.await(10, TimeUnit.SECONDS);
                        ReservationCreateDTO dto = new ReservationCreateDTO();
                        dto.setRoomId(roomId);
                        dto.setSeatId(seatId);
                        dto.setDate(date);
                        dto.setStartSlot(9);
                        dto.setEndSlot(10);
                        reservationService.create(userId, dto);
                        return "OK";
                    } catch (BizException e) {
                        return "BIZ:" + e.getCode();
                    } catch (Throwable t) {
                        return "ERR:" + t.getClass().getSimpleName() + ":" + t.getMessage();
                    }
                }));
            }
            assertTrue(ready.await(10, TimeUnit.SECONDS), "线程未就绪");
            long startMs = System.currentTimeMillis();
            go.countDown();

            int ok = 0;
            int conflict = 0;
            List<String> unexpected = new ArrayList<>();
            for (Future<String> future : futures) {
                String outcome = future.get(30, TimeUnit.SECONDS);
                if ("OK".equals(outcome)) {
                    ok++;
                } else if ("BIZ:40902".equals(outcome)) {
                    conflict++;
                } else {
                    unexpected.add(outcome);
                }
            }
            long elapsedMs = System.currentTimeMillis() - startMs;
            pool.shutdownNow();
            System.out.println("[W2-1] threads=" + THREADS + " ok=" + ok + " conflict=" + conflict
                    + " unexpected=" + unexpected.size() + " elapsedMs=" + elapsedMs
                    + " unexpectedDetail=" + unexpected);

            assertEquals(1, ok, "同一座位同一时段只能成功 1 人；异常结果: " + unexpected);
            assertEquals(THREADS - 1, conflict, "其余请求应返回 SEAT_CONFLICT；异常结果: " + unexpected);
            assertTrue(unexpected.isEmpty(), "出现非预期异常: " + unexpected);

            assertEquals(2, jdbc.queryForObject(
                    "SELECT COUNT(*) FROM seat_reservation_slot WHERE seat_id = ? AND reserve_date = ? " +
                            "AND slot_index IN (9, 10)", Integer.class, seatId, date));
            assertEquals(1, jdbc.queryForObject(
                    "SELECT COUNT(*) FROM seat_reservation WHERE user_id BETWEEN ? AND ? AND reserve_date = ?",
                    Integer.class, USER_ID_BASE + 1, USER_ID_BASE + THREADS, date));
        } finally {
            cleanup(date, seatId);
        }
    }

    private void cleanup(LocalDate date, Long seatId) {
        jdbc.update("DELETE FROM seat_reservation_slot WHERE seat_id = ? AND reserve_date = ?", seatId, date);
        jdbc.update("DELETE FROM seat_reservation WHERE user_id BETWEEN ? AND ?",
                USER_ID_BASE + 1, USER_ID_BASE + THREADS);
        jdbc.update("DELETE FROM message WHERE user_id BETWEEN ? AND ?",
                USER_ID_BASE + 1, USER_ID_BASE + THREADS);
        jdbc.update("DELETE FROM credit_log WHERE user_id BETWEEN ? AND ?",
                USER_ID_BASE + 1, USER_ID_BASE + THREADS);
        jdbc.update("DELETE FROM violation WHERE user_id BETWEEN ? AND ?",
                USER_ID_BASE + 1, USER_ID_BASE + THREADS);
        jdbc.update("DELETE FROM sys_user WHERE id BETWEEN ? AND ?",
                USER_ID_BASE + 1, USER_ID_BASE + THREADS);
    }
}