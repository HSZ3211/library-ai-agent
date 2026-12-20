package com.example.library.service;

import com.example.library.entity.BorrowRecord;
import com.example.library.mapper.BorrowRecordMapper;
import com.example.library.mapper.CreditLogMapper;
import com.example.library.mapper.ViolationMapper;
import com.example.library.entity.Violation;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDate;
import java.util.List;

@Slf4j
@Service
@RequiredArgsConstructor
public class TaskService {

    /** 单笔借阅逾期扣分封顶，与 README/知识库的“每天 2 分、单次最多 20 分”一致。 */
    private static final int OVERDUE_DAILY_DEDUCT = 2;
    private static final int OVERDUE_MAX_DEDUCT = 20;

    private final BorrowRecordMapper borrowMapper;
    private final CreditLogMapper creditLogMapper;
    private final ViolationMapper violationMapper;
    private final CreditService creditService;
    private final MessageService messageService;
    private final ReservationService reservationService;

    @Transactional(rollbackFor = Exception.class)
    public int runOverdue() {
        // 包含已经是 OVERDUE 状态的记录：逾期期间每天都要尝试扣分，
        // 同一记录同一天只扣一次由 credit_log 的 (user, bizType, bizId, bizDate) 唯一键保证。
        List<BorrowRecord> overdue = borrowMapper.listOverdueUnreturned();
        LocalDate today = LocalDate.now(java.time.ZoneId.of("Asia/Shanghai"));
        int count = 0;
        for (BorrowRecord record : overdue) {
            boolean firstMark = borrowMapper.markOverdue(record.getId()) == 1;
            int already = creditLogMapper.sumPenalty(record.getUserId(), "OVERDUE", record.getId());
            int remaining = OVERDUE_MAX_DEDUCT - already;
            if (remaining > 0) {
                int delta = -Math.min(OVERDUE_DAILY_DEDUCT, remaining);
                creditService.changeCredit(record.getUserId(), delta, "OVERDUE", record.getId(), today,
                        "图书逾期每日扣分");
                if (firstMark) {
                    count++;
                }
            }
            if (violationMapper.exists("OVERDUE", record.getId()) == 0) {
                Violation violation = new Violation();
                violation.setUserId(record.getUserId());
                violation.setType("OVERDUE");
                violation.setBizType("BORROW");
                violation.setBizId(record.getId());
                violation.setTarget("借阅记录 " + record.getRecordNo());
                violation.setDeduct(OVERDUE_DAILY_DEDUCT);
                violationMapper.insert(violation);
                messageService.send(record.getUserId(), "BORROW", "图书逾期提醒",
                        "你的借阅记录 " + record.getRecordNo() + " 已逾期，除罚金外每日扣 2 分信用分（单次最多扣 20 分），请尽快归还。",
                        "BORROW", record.getId());
            }
        }
        return count;
    }

    public int runNoShow() {
        return reservationService.processNoShows();
    }

    public int runComplete() {
        return reservationService.processCompleted();
    }

    public int runTask(String name) {
        switch (name) {
            case "overdue":
                return runOverdue();
            case "noshow":
                return runNoShow();
            case "complete":
                return runComplete();
            default:
                throw new com.example.library.common.BizException(40400, "未知任务");
        }
    }
}
