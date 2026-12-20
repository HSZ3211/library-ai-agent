package com.example.library.service;

import com.example.library.common.BizException;
import com.example.library.config.TimeConfig;
import com.example.library.dto.ProposalCreateDTO;
import com.example.library.vo.ProposalVO;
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

import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * 复现手册 01 §4.1：两个不同用户的两个提案同时确认同一座位同一时段。
 * 期望：1 个成功，另 1 个得到 SEAT_CONFLICT（业务冲突），并且冲突方提案状态被记为 CONFLICT。
 * 当前代码的实际表现：冲突方抛 UnexpectedRollbackException（500），且提案状态还是 PENDING。
 */
@SpringBootTest
class ProposalConfirmConcurrencyTest {

    private static final long USER_A = 1L; // 张小明（信用分 100）
    private static final long USER_B = 6L; // 赵思研（信用分 100）
    private static final int ATTEMPTS = 5; // 重复 5 次，提高撞上竞态窗口的概率

    @Autowired private AgentService agentService;
    @Autowired private JdbcTemplate jdbc;

    @Test
    void twoUsersConfirmProposalsForSameSeatConcurrently() throws Exception {
        Long roomId = 1L;
        Long seatId = jdbc.queryForObject(
                "SELECT id FROM seat WHERE room_id = ? AND seat_no = 'A01'", Long.class, roomId);

        List<String> failures = new ArrayList<>();
        for (int attempt = 1; attempt <= ATTEMPTS; attempt++) {
            LocalDate date = LocalDate.now(TimeConfig.ZONE).plusDays(4);
            cleanup(date, seatId);
            String problem = runOnce(roomId, seatId, date);
            cleanup(date, seatId);
            if (!problem.isEmpty()) {
                failures.add("第 " + attempt + " 次: " + problem);
            }
        }
        assertTrue(failures.isEmpty(), "并发确认出现非预期结果:\n" + String.join("\n", failures));
    }

    /** 跑一次并发确认；返回空字符串表示符合预期，否则返回问题描述 */
    private String runOnce(Long roomId, Long seatId, LocalDate date) throws Exception {
        // 两个用户各生成一个指向同一座位同一时段的提案
        ProposalVO p1 = agentService.createProposal(USER_A, dto(roomId, seatId, date));
        ProposalVO p2 = agentService.createProposal(USER_B, dto(roomId, seatId, date));

        ExecutorService pool = Executors.newFixedThreadPool(2);
        CountDownLatch ready = new CountDownLatch(2);
        CountDownLatch go = new CountDownLatch(1);
        try {
            Future<String> f1 = pool.submit(() -> confirm(ready, go, p1.getProposalId(), USER_A));
            Future<String> f2 = pool.submit(() -> confirm(ready, go, p2.getProposalId(), USER_B));
            assertTrue(ready.await(10, TimeUnit.SECONDS), "线程未就绪");
            go.countDown(); // 两个线程同时开跑

            String r1 = f1.get(30, TimeUnit.SECONDS);
            String r2 = f2.get(30, TimeUnit.SECONDS);

            int ok = 0, conflict = 0;
            List<String> unexpected = new ArrayList<>();
            String[] results = {r1, r2};
            for (String r : results) {
                if ("OK".equals(r)) ok++;
                else if ("BIZ:40902".equals(r)) conflict++;
                else unexpected.add(r);
            }
            if (ok != 1 || conflict != 1 || !unexpected.isEmpty()) {
                return "期望 1 个成功 + 1 个 SEAT_CONFLICT，实际 r1=" + r1 + ", r2=" + r2;
            }

            // 状态检查：成功方应 CONFIRMED，冲突方应 CONFLICT（不能停在 PENDING）
            String s1 = jdbc.queryForObject("SELECT status FROM agent_proposal WHERE id = ?",
                    String.class, p1.getProposalId());
            String s2 = jdbc.queryForObject("SELECT status FROM agent_proposal WHERE id = ?",
                    String.class, p2.getProposalId());
            String expected1 = "OK".equals(r1) ? "CONFIRMED" : "CONFLICT";
            String expected2 = "OK".equals(r2) ? "CONFIRMED" : "CONFLICT";
            if (!expected1.equals(s1) || !expected2.equals(s2)) {
                return "提案状态不对: p1=" + s1 + "（期望 " + expected1 + "）, p2=" + s2 + "（期望 " + expected2 + "）";
            }

            // 落库检查：1 条预约 + 2 条时段行（时段 9、10）
            int reservations = jdbc.queryForObject(
                    "SELECT COUNT(*) FROM seat_reservation WHERE reserve_date = ? AND seat_id = ?",
                    Integer.class, date, seatId);
            int slots = jdbc.queryForObject(
                    "SELECT COUNT(*) FROM seat_reservation_slot WHERE reserve_date = ? AND seat_id = ?",
                    Integer.class, date, seatId);
            if (reservations != 1 || slots != 2) {
                return "落库数量不对: reservation=" + reservations + "（期望 1）, slot=" + slots + "（期望 2）";
            }
            return "";
        } finally {
            pool.shutdownNow();
        }
    }

    private String confirm(CountDownLatch ready, CountDownLatch go, String proposalId, long userId) {
        ready.countDown();
        try {
            go.await(10, TimeUnit.SECONDS);
            agentService.confirmProposal(proposalId, userId);
            return "OK";
        } catch (BizException e) {
            return "BIZ:" + e.getCode();
        } catch (Throwable t) {
            return "ERR:" + t.getClass().getSimpleName() + ":" + t.getMessage();
        }
    }

    private ProposalCreateDTO dto(Long roomId, Long seatId, LocalDate date) {
        ProposalCreateDTO dto = new ProposalCreateDTO();
        dto.setRoomId(roomId);
        dto.setSeatId(seatId);
        dto.setDate(date);
        dto.setStartSlot(9);
        dto.setEndSlot(10);
        return dto;
    }

    private void cleanup(LocalDate date, Long seatId) {
        jdbc.update("DELETE FROM seat_reservation_slot WHERE seat_id = ? AND reserve_date = ?", seatId, date);
        jdbc.update("DELETE FROM seat_reservation WHERE seat_id = ? AND reserve_date = ?", seatId, date);
        jdbc.update("DELETE FROM agent_proposal WHERE reserve_date = ? AND user_id IN (?, ?)", date, USER_A, USER_B);
        jdbc.update("DELETE FROM message WHERE user_id IN (?, ?)", USER_A, USER_B);
    }
}