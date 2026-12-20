package com.example.library.service;

import com.example.library.common.BizException;
import com.example.library.common.ErrorCode;
import com.example.library.config.TimeConfig;
import com.example.library.dto.ProposalCreateDTO;
import com.example.library.dto.ReservationCreateDTO;
import com.example.library.entity.SysUser;
import com.example.library.mapper.UserMapper;
import com.example.library.vo.BorrowVO;
import com.example.library.vo.ProposalVO;
import com.example.library.vo.ReservationVO;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.mybatis.spring.SqlSessionTemplate;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.sql.Timestamp;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.LocalTime;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * 业务规则集成测试（H2 演示库）。
 * 单线程用例在测试事务中执行并自动回滚；并发用例自行准备并清理数据。
 */
@SpringBootTest
class BusinessRulesIntegrationTest {

    @Autowired private ReservationService reservationService;
    @Autowired private BorrowService borrowService;
    @Autowired private CreditService creditService;
    @Autowired private TaskService taskService;
    @Autowired private AgentService agentService;
    @Autowired private UserMapper userMapper;
    @Autowired private JdbcTemplate jdbc;
    @Autowired private SqlSessionTemplate sqlSessionTemplate;
    @Autowired private TimeConfig.AdjustableClock clock;

    @AfterEach
    void resetClock() {
        clock.reset();
    }

    private ReservationCreateDTO reservation(Long roomId, Long seatId, LocalDate date, int start, int end) {
        ReservationCreateDTO dto = new ReservationCreateDTO();
        dto.setRoomId(roomId);
        dto.setSeatId(seatId);
        dto.setDate(date);
        dto.setStartSlot(start);
        dto.setEndSlot(end);
        return dto;
    }

    private static BizException expectBiz(int code, Runnable action) {
        BizException ex = assertThrows(BizException.class, action::run);
        assertEquals(code, ex.getCode(), ex.getMessage());
        return ex;
    }

    // ------------------------------------------------------------------ 预约

    @Test
    @Transactional
    void sameDayStartedSlotIsRejected() {
        LocalDate today = LocalDate.now(TimeConfig.ZONE);
        // 固定为今天 14:05：第 7 段（14:00-15:00）已开始但尚未结束，旧逻辑会放行
        clock.setInstant(LocalDateTime.of(today, LocalTime.of(14, 5)).atZone(TimeConfig.ZONE).toInstant());

        BizException started = expectBiz(ErrorCode.BAD_REQUEST,
                () -> reservationService.create(1L, reservation(1L, null, today, 7, 8)));
        assertTrue(started.getMessage().contains("已开始或已过去"), started.getMessage());

        BizException ended = expectBiz(ErrorCode.BAD_REQUEST,
                () -> reservationService.create(1L, reservation(1L, null, today, 6, 6)));
        assertTrue(ended.getMessage().contains("已开始或已过去"), ended.getMessage());

        // 尚未开始的当天时段仍可正常预约
        ReservationVO ok = reservationService.create(1L, reservation(1L, null, today, 8, 9));
        assertNotNull(ok.getId());
        assertEquals("PENDING", ok.getStatus());
    }

    @Test
    @Transactional
    void dailyLimitMaxTwoReservations() {
        LocalDate date = LocalDate.now(TimeConfig.ZONE).plusDays(1);
        reservationService.create(1L, reservation(1L, null, date, 1, 2));
        reservationService.create(1L, reservation(1L, null, date, 3, 4));
        BizException ex = expectBiz(ErrorCode.LIMIT_EXCEEDED,
                () -> reservationService.create(1L, reservation(1L, null, date, 5, 6)));
        assertTrue(ex.getMessage().contains("每天最多预约 2 次"), ex.getMessage());
    }

    @Test
    @Transactional
    void dailyLimitMaxSixSlots() {
        LocalDate date = LocalDate.now(TimeConfig.ZONE).plusDays(2);
        reservationService.create(1L, reservation(1L, null, date, 1, 4));
        // 第 2 次预约 3 个时段，累计 7 > 6，应在次数上限之前被时段上限拦截
        BizException ex = expectBiz(ErrorCode.LIMIT_EXCEEDED,
                () -> reservationService.create(1L, reservation(1L, null, date, 6, 8)));
        assertTrue(ex.getMessage().contains("6 个时段"), ex.getMessage());
    }

    @Test
    @Transactional
    void sameUserOverlappingSlotIsRejected() {
        LocalDate date = LocalDate.now(TimeConfig.ZONE).plusDays(3);
        reservationService.create(1L, reservation(1L, null, date, 7, 8));
        BizException ex = expectBiz(ErrorCode.SEAT_CONFLICT,
                () -> reservationService.create(1L, reservation(2L, null, date, 8, 9)));
        assertTrue(ex.getMessage().contains("已有其他预约"), ex.getMessage());
    }

    @Test
    @Transactional
    void lowCreditUserCannotReserveOrBorrow() {
        LocalDate date = LocalDate.now(TimeConfig.ZONE).plusDays(1);
        expectBiz(ErrorCode.CREDIT_LOW, () -> reservationService.create(2L, reservation(1L, null, date, 1, 2)));
        expectBiz(ErrorCode.CREDIT_LOW, () -> borrowService.borrow(2L, 3L, null, "SELF", null));
    }

    // ------------------------------------------------------------------ 提案

    @Test
    @Transactional
    void proposalConfirmIsIdempotent() {
        LocalDate date = LocalDate.now(TimeConfig.ZONE).plusDays(1);
        ProposalCreateDTO dto = new ProposalCreateDTO();
        dto.setRoomId(1L);
        dto.setDate(date);
        dto.setStartSlot(11);
        dto.setEndSlot(12);
        ProposalVO proposal = agentService.createProposal(1L, dto);
        assertEquals("PENDING", proposal.getStatus());

        ReservationVO first = agentService.confirmProposal(proposal.getProposalId(), 1L);
        ReservationVO second = agentService.confirmProposal(proposal.getProposalId(), 1L);
        assertNotNull(first.getId());
        assertEquals(first.getId(), second.getId());
        assertEquals(first.getReservationNo(), second.getReservationNo());
        Integer rows = jdbc.queryForObject(
                "SELECT COUNT(*) FROM seat_reservation WHERE user_id = 1 AND reserve_date = ? AND start_slot = 11",
                Integer.class, date);
        assertEquals(1, rows);
        Integer slots = jdbc.queryForObject(
                "SELECT COUNT(*) FROM seat_reservation_slot WHERE reservation_id = ?", Integer.class, first.getId());
        assertEquals(2, slots);
    }

    @Test
    @Transactional
    void expiredProposalReturnsProposalExpired() {
        LocalDate date = LocalDate.now(TimeConfig.ZONE).plusDays(1);
        ProposalCreateDTO dto = new ProposalCreateDTO();
        dto.setRoomId(1L);
        dto.setDate(date);
        dto.setStartSlot(9);
        dto.setEndSlot(10);
        ProposalVO proposal = agentService.createProposal(1L, dto);
        jdbc.update("UPDATE agent_proposal SET expires_at = ? WHERE id = ?",
                Timestamp.valueOf(LocalDateTime.now(TimeConfig.ZONE).minusMinutes(1)), proposal.getProposalId());
        expectBiz(ErrorCode.PROPOSAL_EXPIRED,
                () -> agentService.confirmProposal(proposal.getProposalId(), 1L));
    }

    // ------------------------------------------------------------------ 违约与信用

    @Test
    @Transactional
    void noShowDeductsTenAndReleasesSeat() {
        LocalDate date = LocalDate.now(TimeConfig.ZONE).plusDays(1);
        ReservationVO vo = reservationService.create(1L, reservation(1L, null, date, 7, 8));
        LocalDateTime pastStart = LocalDateTime.now(TimeConfig.ZONE).minusMinutes(31);
        jdbc.update("UPDATE seat_reservation SET start_time = ?, end_time = ? WHERE id = ?",
                Timestamp.valueOf(pastStart), Timestamp.valueOf(pastStart.plusHours(1)), vo.getId());

        int handled = reservationService.processNoShows();
        assertEquals(1, handled);
        assertEquals("NO_SHOW", jdbc.queryForObject(
                "SELECT status FROM seat_reservation WHERE id = ?", String.class, vo.getId()));
        assertEquals(0, jdbc.queryForObject(
                "SELECT COUNT(*) FROM seat_reservation_slot WHERE reservation_id = ?", Integer.class, vo.getId()));
        assertEquals(90, userMapper.findById(1L).getCreditScore());
        assertEquals(1, jdbc.queryForObject(
                "SELECT COUNT(*) FROM violation WHERE type = 'NO_SHOW' AND biz_id = ? AND deduct = 10",
                Integer.class, vo.getId()));
    }

    @Test
    @Transactional
    void creditPositiveGainCappedAtTwoPerDay() {
        LocalDate today = LocalDate.now(TimeConfig.ZONE);
        assertEquals(79, creditService.changeCredit(3L, 1, "RETURN_ON_TIME", 9001L, today, "按时归还"));
        assertEquals(80, creditService.changeCredit(3L, 1, "CHECKIN_ON_TIME", 9002L, today, "按时签到"));
        // 当天正向加分已满 2 分，第三次不再增加
        assertEquals(80, creditService.changeCredit(3L, 1, "RETURN_ON_TIME", 9003L, today, "按时归还"));
        assertEquals(80, userMapper.findById(3L).getCreditScore());
    }

    @Test
    @Transactional
    void overdueTaskDeductsAndIsIdempotentSameDay() {
        LocalDate today = LocalDate.now(TimeConfig.ZONE);
        // 种子数据：user 3 信用 78，借阅记录 2 已逾期且状态为 OVERDUE
        taskService.runOverdue();
        assertEquals(76, userMapper.findById(3L).getCreditScore());
        Integer todayLogs = jdbc.queryForObject(
                "SELECT COUNT(*) FROM credit_log WHERE user_id = 3 AND biz_type = 'OVERDUE' AND biz_id = 2 AND biz_date = ?",
                Integer.class, today);
        assertEquals(1, todayLogs);

        // 同一天重复执行任务不重复扣分
        taskService.runOverdue();
        assertEquals(76, userMapper.findById(3L).getCreditScore());
        assertEquals(1, jdbc.queryForObject(
                "SELECT COUNT(*) FROM credit_log WHERE user_id = 3 AND biz_type = 'OVERDUE' AND biz_id = 2 AND biz_date = ?",
                Integer.class, today));
    }

    @Test
    @Transactional
    void overdueTaskCapsAtTwentyPoints() {
        LocalDate today = LocalDate.now(TimeConfig.ZONE);
        // 模拟此前 10 天每天已扣 2 分：78 - 20 = 58，已达单次封顶
        for (int i = 10; i >= 1; i--) {
            creditService.changeCredit(3L, -2, "OVERDUE", 2L, today.minusDays(i), "历史逾期扣分");
        }
        assertEquals(58, userMapper.findById(3L).getCreditScore());

        taskService.runOverdue();
        assertEquals(58, userMapper.findById(3L).getCreditScore());
        Integer penalty = jdbc.queryForObject(
                "SELECT COALESCE(SUM(-delta), 0) FROM credit_log WHERE user_id = 3 AND biz_type = 'OVERDUE' AND biz_id = 2",
                Integer.class);
        assertEquals(20, penalty);
        assertEquals(0, jdbc.queryForObject(
                "SELECT COUNT(*) FROM credit_log WHERE user_id = 3 AND biz_type = 'OVERDUE' AND biz_id = 2 AND biz_date = ?",
                Integer.class, today));
    }

    // ------------------------------------------------------------------ 借阅

    @Test
    @Transactional
    void returnOverdueSettlesFineAndRemainingDeduction() {
        BorrowVO borrowed = borrowService.borrow(1L, 4L, null, "SELF", null);
        LocalDate today = LocalDate.now(TimeConfig.ZONE);
        // 模拟逾期 3 天归还（期间未跑每日任务）
        jdbc.update("UPDATE borrow_record SET borrow_date = ?, due_date = ? WHERE id = ?",
                today.minusDays(33), today.minusDays(3), borrowed.getId());

        BorrowVO returned = borrowService.returnBook(borrowed.getId(), 1L, false, null);
        assertEquals("RETURNED", returned.getStatus());
        // 逾期 3 天 × 0.10 元/天 = 0.30 元
        assertEquals(0, new BigDecimal("0.30").compareTo(returned.getFineAmount()));
        assertEquals("UNPAID", returned.getFineStatus());
        // 3 天 × 2 分 = 6 分
        assertEquals(94, userMapper.findById(1L).getCreditScore());
        assertEquals(1, jdbc.queryForObject(
                "SELECT COUNT(*) FROM violation WHERE type = 'OVERDUE' AND biz_id = ? AND deduct = 6",
                Integer.class, borrowed.getId()));
    }

    @Test
    @Transactional
    void returnOverdueAfterDailyTaskDoesNotDoubleDeduct() {
        BorrowVO borrowed = borrowService.borrow(1L, 4L, null, "SELF", null);
        LocalDate today = LocalDate.now(TimeConfig.ZONE);
        jdbc.update("UPDATE borrow_record SET borrow_date = ?, due_date = ? WHERE id = ?",
                today.minusDays(31), today.minusDays(1), borrowed.getId());

        taskService.runOverdue();   // 当天已扣 2 分
        assertEquals(98, userMapper.findById(1L).getCreditScore());

        borrowService.returnBook(borrowed.getId(), 1L, false, null);
        // 目标扣 2 分，已扣 2 分，不重复扣
        assertEquals(98, userMapper.findById(1L).getCreditScore());
        assertEquals(1, jdbc.queryForObject(
                "SELECT COUNT(*) FROM credit_log WHERE user_id = 1 AND biz_type = 'OVERDUE' AND biz_id = ?",
                Integer.class, borrowed.getId()));
    }

    @Test
    @Transactional
    void renewWithinTenDaysOfDueAndLiteratureCannotRenew() {
        LocalDate today = LocalDate.now(TimeConfig.ZONE);
        // 记录 1（user1 借 book1，计算机类）应还 today+25，尚未进入“到期前 10 天内”窗口
        BizException early = expectBiz(ErrorCode.STATE_INVALID, () -> borrowService.renew(1L, 1L, false));
        assertTrue(early.getMessage().contains("10 天"), early.getMessage());

        // 调到 5 天后到期：续借成功，应还日期 +30 天
        jdbc.update("UPDATE borrow_record SET due_date = ? WHERE id = 1", today.plusDays(5));
        sqlSessionTemplate.clearCache(); // JdbcTemplate 直连更新不会清 MyBatis 一级缓存
        BorrowVO renewed = borrowService.renew(1L, 1L, false);
        assertEquals(today.plusDays(35), renewed.getDueDate());
        assertEquals(1, renewed.getRenewCount());

        // 续借后应还日期已不在 10 天窗口内：再次续借被拒
        expectBiz(ErrorCode.STATE_INVALID, () -> borrowService.renew(1L, 1L, false));
        // 进入窗口后可以再次续借（办法未限制续借次数）
        jdbc.update("UPDATE borrow_record SET due_date = ? WHERE id = 1", today.plusDays(3));
        sqlSessionTemplate.clearCache();
        BorrowVO again = borrowService.renew(1L, 1L, false);
        assertEquals(today.plusDays(33), again.getDueDate());
        assertEquals(2, again.getRenewCount());

        // 文学类图书不得续借：user1 借《红楼梦》（book 5）
        BorrowVO literature = borrowService.borrow(1L, 5L, null, "SELF", null);
        jdbc.update("UPDATE borrow_record SET due_date = ? WHERE id = ?", today.plusDays(2), literature.getId());
        BizException litEx = expectBiz(ErrorCode.STATE_INVALID,
                () -> borrowService.renew(literature.getId(), 1L, false));
        assertTrue(litEx.getMessage().contains("文学类"), litEx.getMessage());

        // 已逾期记录（user3 记录 2，状态 OVERDUE）不可续借
        expectBiz(ErrorCode.STATE_INVALID, () -> borrowService.renew(2L, 3L, false));
    }

    @Test
    @Transactional
    void fineLockThresholdDependsOnReaderType() {
        LocalDate today = LocalDate.now(TimeConfig.ZONE);
        // 本科生（user1）：欠款 0.90 元未达 1 元，仍可借；达 1.00 元锁定
        jdbc.update("UPDATE borrow_record SET fine_amount = 0.90, fine_status = 'UNPAID' WHERE id = 1");
        BorrowVO ok = borrowService.borrow(1L, 3L, null, "SELF", null);
        assertNotNull(ok.getId());
        jdbc.update("UPDATE borrow_record SET fine_amount = 1.00 WHERE id = 1");
        BizException ex = expectBiz(ErrorCode.UNPAID_OR_OVERDUE,
                () -> borrowService.borrow(1L, 4L, null, "SELF", null));
        assertTrue(ex.getMessage().contains("锁定"), ex.getMessage());
        // 续借同样受锁定影响
        jdbc.update("UPDATE borrow_record SET due_date = ? WHERE id = ?", today.plusDays(5), ok.getId());
        expectBiz(ErrorCode.UNPAID_OR_OVERDUE, () -> borrowService.renew(ok.getId(), 1L, false));

        // 教职工（lib01，user4）：欠款 4.99 元未达 5 元，可借；达 5.00 元锁定
        jdbc.update("INSERT INTO borrow_record (record_no, user_id, book_id, copy_id, borrow_date, due_date, return_date, " +
                        "status, renew_count, fine_amount, fine_status, channel) " +
                        "VALUES ('BTESTSTAFF01', 4, 6, 19, ?, ?, ?, 'RETURNED', 0, 4.99, 'UNPAID', 'SELF')",
                today.minusDays(10), today.minusDays(5), today.minusDays(5));
        BorrowVO staffOk = borrowService.borrow(4L, 7L, null, "SELF", null);
        assertNotNull(staffOk.getId());
        jdbc.update("UPDATE borrow_record SET fine_amount = 5.00 WHERE record_no = 'BTESTSTAFF01'");
        BizException staffEx = expectBiz(ErrorCode.UNPAID_OR_OVERDUE,
                () -> borrowService.borrow(4L, 8L, null, "SELF", null));
        assertTrue(staffEx.getMessage().contains("5.00"), staffEx.getMessage());

        // 缴清欠款后解锁，并可正常处理罚金状态
        borrowService.handleFine(2L, "PAID", 4L);
        assertEquals("PAID", jdbc.queryForObject(
                "SELECT fine_status FROM borrow_record WHERE id = 2", String.class));
        expectBiz(ErrorCode.BAD_REQUEST, () -> borrowService.handleFine(2L, "UNKNOWN", 4L));
    }

    @Test
    @Transactional
    void undergraduateLimitsAndLoanPeriod() {
        LocalDate today = LocalDate.now(TimeConfig.ZONE);
        // user1 已有 1 条在借（book1 计算机类，借期 30 天）
        // 文学类最多 3 册：借满 3 册后第 4 册被拒
        BorrowVO lit1 = borrowService.borrow(1L, 6L, null, "SELF", null);
        BorrowVO lit2 = borrowService.borrow(1L, 10L, null, "SELF", null);
        BorrowVO lit3 = borrowService.borrow(1L, 5L, null, "SELF", null);
        assertEquals(today.plusDays(30), lit1.getDueDate());
        assertEquals(today.plusDays(30), lit2.getDueDate());
        assertEquals(today.plusDays(30), lit3.getDueDate());
        BizException litEx = expectBiz(ErrorCode.LIMIT_EXCEEDED,
                () -> borrowService.borrow(1L, 5L, null, "SELF", null));
        assertTrue(litEx.getMessage().contains("文学类图书最多可借 3 册"), litEx.getMessage());

        // 再借 6 册非文学类，达到本科生总上限 10 册
        long[] more = {2L, 3L, 3L, 4L, 4L, 7L};
        for (long bookId : more) {
            BorrowVO vo = borrowService.borrow(1L, bookId, null, "SELF", null);
            assertEquals(today.plusDays(30), vo.getDueDate());
        }
        BizException maxEx = expectBiz(ErrorCode.LIMIT_EXCEEDED,
                () -> borrowService.borrow(1L, 9L, null, "SELF", null));
        assertTrue(maxEx.getMessage().contains("10 册"), maxEx.getMessage());
    }

    @Test
    @Transactional
    void graduateAndStaffLoanPeriodsAndLiteratureLimit() {
        LocalDate today = LocalDate.now(TimeConfig.ZONE);
        // 研究生（user6）：非文学 90 天，文学类 30 天
        BorrowVO gradCs = borrowService.borrow(6L, 3L, null, "SELF", null);
        assertEquals(today.plusDays(90), gradCs.getDueDate());
        BorrowVO gradLit = borrowService.borrow(6L, 5L, null, "SELF", null);
        assertEquals(today.plusDays(30), gradLit.getDueDate());
        // 教职工（user4）：非文学 90 天，文学类 30 天
        BorrowVO staffHist = borrowService.borrow(4L, 8L, null, "SELF", null);
        assertEquals(today.plusDays(90), staffHist.getDueDate());
        BorrowVO staffLit = borrowService.borrow(4L, 6L, null, "SELF", null);
        assertEquals(today.plusDays(30), staffLit.getDueDate());

        // 研究生文学类上限 5 册：当前已借 1 册（book5），再借 4 册后第 6 册被拒
        for (int i = 0; i < 3; i++) {
            borrowService.borrow(6L, 5L, null, "SELF", null);
        }
        borrowService.borrow(6L, 10L, null, "SELF", null);
        BizException litEx = expectBiz(ErrorCode.LIMIT_EXCEEDED,
                () -> borrowService.borrow(6L, 10L, null, "SELF", null));
        assertTrue(litEx.getMessage().contains("文学类图书最多可借 5 册"), litEx.getMessage());
    }

    @Test
    @Transactional
    void overdueFineCappedAtBookPrice() {
        LocalDate today = LocalDate.now(TimeConfig.ZONE);
        BorrowVO borrowed = borrowService.borrow(1L, 4L, null, "SELF", null); // book4 书价 45.00
        // 模拟逾期 1000 天：0.10 × 1000 = 100 元，应封顶为书价 45.00
        jdbc.update("UPDATE borrow_record SET borrow_date = ?, due_date = ? WHERE id = ?",
                today.minusDays(1000), today.minusDays(1000), borrowed.getId());
        BorrowVO returned = borrowService.returnBook(borrowed.getId(), 1L, false, null);
        assertEquals(0, new BigDecimal("45.00").compareTo(returned.getFineAmount()));
        assertEquals("UNPAID", returned.getFineStatus());
    }

    @Test
    @Transactional
    void aiAlternativeWalksThroughAllAlternativesWithoutBouncingBack() {
        LocalDate date = LocalDate.now(TimeConfig.ZONE).plusDays(1);
        Long seatA01 = jdbc.queryForObject(
                "SELECT id FROM seat WHERE room_id = 1 AND seat_no = 'A01'", Long.class);
        ProposalCreateDTO dto = new ProposalCreateDTO();
        dto.setRoomId(1L);
        dto.setSeatId(seatA01);
        dto.setDate(date);
        dto.setStartSlot(5);
        dto.setEndSlot(6);

        ProposalVO p1 = agentService.createProposal(1L, dto);
        assertEquals("A01", p1.getSeatNo());
        assertEquals(3, p1.getAlternatives().size());
        assertEquals("A02", p1.getAlternatives().get(0).getSeatNo());

        // 第一次换座 → A02，备选只剩 A03、A04，不再把 A01 放回备选
        ProposalVO p2 = agentService.useAlternative(p1.getProposalId(), 1L);
        assertEquals("A02", p2.getSeatNo());
        assertEquals(2, p2.getAlternatives().size());
        assertEquals("A03", p2.getAlternatives().get(0).getSeatNo());
        assertEquals("A04", p2.getAlternatives().get(1).getSeatNo());

        // 第二次 → A03，备选只剩 A04
        ProposalVO p3 = agentService.useAlternative(p2.getProposalId(), 1L);
        assertEquals("A03", p3.getSeatNo());
        assertEquals(1, p3.getAlternatives().size());
        assertEquals("A04", p3.getAlternatives().get(0).getSeatNo());

        // 第三次 → A04，备选耗尽；再次点击应提示没有更多备选
        ProposalVO p4 = agentService.useAlternative(p3.getProposalId(), 1L);
        assertEquals("A04", p4.getSeatNo());
        assertTrue(p4.getAlternatives().isEmpty());
        expectBiz(ErrorCode.SEAT_CONFLICT,
                () -> agentService.useAlternative(p4.getProposalId(), 1L));
    }
}
