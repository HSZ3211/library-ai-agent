package com.example.library.service;

import com.example.library.entity.CreditLog;
import com.example.library.entity.SysUser;
import com.example.library.mapper.BorrowRecordMapper;
import com.example.library.mapper.CreditLogMapper;
import com.example.library.mapper.UserMapper;
import com.example.library.vo.CreditInfoVO;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.List;

@Service
@RequiredArgsConstructor
public class CreditService {

    private final UserMapper userMapper;
    private final CreditLogMapper creditLogMapper;
    private final BorrowRecordMapper borrowRecordMapper;
    private final MessageService messageService;

    /** 借阅上限按读者类型（本科生 10 册 / 研究生与教职工 20 册），见《图书借阅规则》。 */
    public static int borrowLimitOf(SysUser user) {
        return BorrowRules.maxTotalBorrows(BorrowRules.readerTypeOf(user));
    }

    /**
     * Changes credit score atomically. A unique (user, bizType, bizId, bizDate) key makes
     * scheduled tasks and retried requests idempotent. Positive changes are capped at +2/day.
     */
    @Transactional(rollbackFor = Exception.class)
    public int changeCredit(Long userId, int delta, String bizType, Long bizId,
                            LocalDate bizDate, String reason) {
        SysUser user = userMapper.selectForUpdate(userId);
        if (user == null) {
            return 0;
        }
        if (creditLogMapper.exists(userId, bizType, bizId, bizDate) > 0) {
            return user.getCreditScore();
        }
        int applied = delta;
        if (delta > 0) {
            int positiveToday = creditLogMapper.sumPositive(userId, bizDate);
            int remaining = 2 - positiveToday;
            if (remaining <= 0) {
                return user.getCreditScore();
            }
            applied = Math.min(delta, remaining);
        }
        int before = user.getCreditScore();
        int after = Math.max(0, Math.min(100, before + applied));
        applied = after - before;
        userMapper.adjustCredit(userId, applied);

        CreditLog log = new CreditLog();
        log.setUserId(userId);
        log.setDelta(applied);
        log.setScoreAfter(after);
        log.setBizType(bizType);
        log.setBizId(bizId);
        log.setBizDate(bizDate);
        log.setReason(reason);
        creditLogMapper.insert(log);
        return after;
    }

    @Transactional(rollbackFor = Exception.class)
    public int manualAdjust(Long userId, int delta, String reason, Long adminId) {
        SysUser user = userMapper.selectForUpdate(userId);
        if (user == null) {
            throw new com.example.library.common.BizException(40400, "用户不存在");
        }
        int before = user.getCreditScore();
        int after = Math.max(0, Math.min(100, before + delta));
        int applied = after - before;
        userMapper.adjustCredit(userId, applied);
        CreditLog log = new CreditLog();
        log.setUserId(userId);
        log.setDelta(applied);
        log.setScoreAfter(after);
        log.setBizType("MANUAL");
        log.setBizId(Math.abs(System.nanoTime()));
        log.setBizDate(LocalDate.now(java.time.ZoneId.of("Asia/Shanghai")));
        log.setReason((reason == null ? "管理员调整" : reason) + "（操作人 " + adminId + "）");
        creditLogMapper.insert(log);
        messageService.send(userId, "CREDIT", "信用分调整通知",
                "管理员将你的信用分从 " + before + " 调整为 " + after + "，原因：" + reason, "CREDIT", null);
        return after;
    }

    public CreditInfoVO info(Long userId) {
        SysUser user = userMapper.findById(userId);
        if (user == null) {
            throw new com.example.library.common.BizException(40400, "用户不存在");
        }
        int score = user.getCreditScore();
        String readerType = BorrowRules.readerTypeOf(user);
        int limit = BorrowRules.maxTotalBorrows(readerType);
        int active = borrowRecordMapper.countActive(userId);
        int overdue = borrowRecordMapper.countOverdue(userId);
        BigDecimal unpaid = borrowRecordMapper.sumUnpaidFine(userId);
        if (unpaid == null) unpaid = BigDecimal.ZERO;
        BigDecimal lockThreshold = BorrowRules.fineLockThreshold(readerType);
        boolean fineLocked = unpaid.compareTo(lockThreshold) >= 0;

        CreditInfoVO vo = new CreditInfoVO();
        vo.setCreditScore(score);
        vo.setBorrowLimit(limit);
        vo.setActiveBorrows(active);
        vo.setOverdueCount(overdue);
        vo.setUnpaidFine(unpaid);
        vo.setCanBorrow(score >= 60 && active < limit && !fineLocked);
        vo.setCanReserve(score >= 60);
        if (score >= 80) {
            vo.setLevel("优秀");
            String borrowState = fineLocked
                    ? "未缴欠款已达 " + lockThreshold + " 元，借阅权限已锁定，缴清后恢复"
                    : active >= limit
                    ? "在借已达上限 " + limit + " 册，归还后可继续借阅"
                    : "可借 " + limit + " 册";
            vo.setSummary("信用良好，" + borrowState + "、可正常预约座位");
        } else if (score >= 60) {
            vo.setLevel("良好");
            String borrowState = fineLocked
                    ? "未缴欠款已达 " + lockThreshold + " 元，借阅权限已锁定，缴清后恢复"
                    : active >= limit
                    ? "在借已达上限 " + limit + " 册，归还后可继续借阅"
                    : "可借 " + limit + " 册";
            vo.setSummary("信用分 60–79，可正常预约座位，" + borrowState + "；按时归还与签到可逐步恢复");
        } else {
            vo.setLevel("冻结");
            vo.setSummary("信用分低于 60，暂停借阅与预约，请先处理逾期与违约");
        }
        return vo;
    }

    public List<CreditLog> logs(Long userId) {
        return creditLogMapper.listByUser(userId);
    }
}
