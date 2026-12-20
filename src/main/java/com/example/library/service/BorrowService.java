package com.example.library.service;

import com.example.library.common.BizException;
import com.example.library.common.ErrorCode;
import com.example.library.common.PageResult;
import com.example.library.entity.*;
import com.example.library.mapper.*;
import com.example.library.util.CodeGenerator;
import com.example.library.vo.BorrowVO;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.LocalDate;
import java.time.temporal.ChronoUnit;
import java.util.List;

@Service
@RequiredArgsConstructor
public class BorrowService {

    private final UserMapper userMapper;
    private final BookMapper bookMapper;
    private final BookCopyMapper copyMapper;
    private final BorrowRecordMapper borrowMapper;
    private final ViolationMapper violationMapper;
    private final CreditLogMapper creditLogMapper;
    private final CreditService creditService;
    private final MessageService messageService;
    private final CodeGenerator codeGenerator;

    @Transactional(rollbackFor = Exception.class)
    public BorrowVO borrow(Long userId, Long bookId, String barcode, String channel, Long operatorId) {
        SysUser user = userMapper.selectForUpdate(userId);
        if (user == null || user.getStatus() == null || user.getStatus() != 1) {
            throw new BizException(ErrorCode.UNAUTHORIZED, "账号不可用");
        }
        if (user.getCreditScore() < 60) {
            throw new BizException(ErrorCode.CREDIT_LOW, "信用分低于 60，暂停借阅");
        }
        String readerType = BorrowRules.readerTypeOf(user);
        BigDecimal unpaidFine = borrowMapper.sumUnpaidFine(userId);
        if (unpaidFine == null) unpaidFine = BigDecimal.ZERO;
        BigDecimal lockThreshold = BorrowRules.fineLockThreshold(readerType);
        if (unpaidFine.compareTo(lockThreshold) >= 0) {
            throw new BizException(ErrorCode.UNPAID_OR_OVERDUE,
                    "未缴超期欠款已达 " + lockThreshold + " 元，借阅权限已锁定，请先缴清欠款");
        }
        int limit = BorrowRules.maxTotalBorrows(readerType);
        if (borrowMapper.countActive(userId) >= limit) {
            throw new BizException(ErrorCode.LIMIT_EXCEEDED, "已达借阅上限（" + limit + " 册）");
        }

        Book book = bookMapper.findById(bookId);
        if (book == null || book.getStatus() == null || book.getStatus() != 1) {
            throw new BizException(ErrorCode.NOT_FOUND, "图书不存在或已下架");
        }
        if (BorrowRules.isLiterature(book)) {
            int literatureLimit = BorrowRules.maxLiteratureBorrows(readerType);
            int activeLiterature = borrowMapper.countActiveByCategory(userId, BorrowRules.LITERATURE_CATEGORY);
            if (activeLiterature >= literatureLimit) {
                throw new BizException(ErrorCode.LIMIT_EXCEEDED,
                        "文学类图书最多可借 " + literatureLimit + " 册");
            }
        }
        BookCopy copy;
        if (barcode != null && !barcode.trim().isEmpty()) {
            copy = copyMapper.findByBarcode(barcode.trim());
            if (copy == null || !copy.getBookId().equals(bookId)) {
                throw new BizException(ErrorCode.COPY_UNAVAILABLE, "该条码不属于所选图书");
            }
        } else {
            copy = copyMapper.selectAvailableOne(bookId);
        }
        if (copy == null || copy.getStatus() == null || copy.getStatus() != 0) {
            throw new BizException(ErrorCode.COPY_UNAVAILABLE, "该图书暂无可借副本");
        }
        if (copyMapper.markBorrowed(copy.getId()) != 1) {
            throw new BizException(ErrorCode.COPY_UNAVAILABLE, "该副本已被其他读者借出");
        }
        if (bookMapper.decreaseAvailable(bookId) != 1) {
            throw new BizException(ErrorCode.COPY_UNAVAILABLE, "该图书已无可借副本");
        }

        LocalDate today = codeGenerator.today();
        BorrowRecord record = new BorrowRecord();
        record.setRecordNo(codeGenerator.next("B", "BORROW"));
        record.setUserId(userId);
        record.setBookId(bookId);
        record.setCopyId(copy.getId());
        record.setBorrowDate(today);
        record.setDueDate(today.plusDays(BorrowRules.loanDays(readerType, book)));
        record.setStatus("BORROWED");
        record.setChannel(channel);
        record.setOperatorId(operatorId);
        borrowMapper.insert(record);

        messageService.send(userId, "BORROW", "借阅成功",
                "《" + book.getTitle() + "》已借出，应还日期 " + record.getDueDate() + "，副本条码 " + copy.getBarcode() + "。",
                "BORROW", record.getId());
        return buildVO(record);
    }

    public PageResult<BorrowVO> myBorrows(Long userId, String status) {
        List<BorrowVO> list = borrowMapper.listMy(userId, status);
        list.forEach(this::fillOverdueDays);
        return new PageResult<>(list, list.size(), 1, list.size());
    }

    public PageResult<BorrowVO> adminList(String status, String keyword, int page, int size) {
        page = Math.max(1, page);
        size = Math.min(Math.max(1, size), 100);
        int offset = (page - 1) * size;
        List<BorrowVO> list = borrowMapper.listAdmin(status, trim(keyword), offset, size);
        list.forEach(this::fillOverdueDays);
        long total = borrowMapper.countAdmin(status, trim(keyword));
        return new PageResult<>(list, total, page, size);
    }

    @Transactional(rollbackFor = Exception.class)
    public BorrowVO renew(Long recordId, Long userId, boolean admin) {
        BorrowRecord record = borrowMapper.findById(recordId);
        if (record == null) {
            throw new BizException(ErrorCode.NOT_FOUND, "借阅记录不存在");
        }
        if (!admin && !record.getUserId().equals(userId)) {
            throw new BizException(ErrorCode.FORBIDDEN, "无权操作该记录");
        }
        if (!"BORROWED".equals(record.getStatus())) {
            throw new BizException(ErrorCode.STATE_INVALID, "当前状态不可续借");
        }
        Book book = bookMapper.findById(record.getBookId());
        if (BorrowRules.isLiterature(book)) {
            throw new BizException(ErrorCode.STATE_INVALID, "文学类图书不得续借");
        }
        LocalDate today = codeGenerator.today();
        if (record.getDueDate().isBefore(today)) {
            throw new BizException(ErrorCode.UNPAID_OR_OVERDUE, "图书已逾期，无法续借");
        }
        if (today.isBefore(record.getDueDate().minusDays(BorrowRules.RENEW_WINDOW_DAYS))) {
            throw new BizException(ErrorCode.STATE_INVALID,
                    "续借手续必须在到期前 " + BorrowRules.RENEW_WINDOW_DAYS + " 天内办理");
        }
        SysUser owner = userMapper.findById(record.getUserId());
        BigDecimal unpaidFine = borrowMapper.sumUnpaidFine(record.getUserId());
        if (unpaidFine == null) unpaidFine = BigDecimal.ZERO;
        BigDecimal lockThreshold = BorrowRules.fineLockThreshold(BorrowRules.readerTypeOf(owner));
        if (unpaidFine.compareTo(lockThreshold) >= 0) {
            throw new BizException(ErrorCode.UNPAID_OR_OVERDUE,
                    "未缴超期欠款已达 " + lockThreshold + " 元，借阅权限已锁定，请先缴清欠款");
        }
        LocalDate newDue = record.getDueDate().plusDays(BorrowRules.RENEW_DAYS);
        if (borrowMapper.renew(recordId, newDue) != 1) {
            throw new BizException(ErrorCode.STATE_INVALID, "续借失败，请刷新后重试");
        }
        messageService.send(record.getUserId(), "BORROW", "续借成功",
                "借阅记录 " + record.getRecordNo() + " 已续借，应还日期调整为 " + newDue
                        + "（续借期限 " + BorrowRules.RENEW_DAYS + " 天）。", "BORROW", recordId);
        return buildVO(borrowMapper.findById(recordId));
    }

    @Transactional(rollbackFor = Exception.class)
    public BorrowVO returnBook(Long recordId, Long userId, boolean admin, Long operatorId) {
        BorrowRecord record = borrowMapper.findById(recordId);
        if (record == null) {
            throw new BizException(ErrorCode.NOT_FOUND, "借阅记录不存在");
        }
        if (!admin && !record.getUserId().equals(userId)) {
            throw new BizException(ErrorCode.FORBIDDEN, "无权操作该记录");
        }
        LocalDate today = codeGenerator.today();
        int rows = borrowMapper.markReturned(recordId, today);
        if (rows == 0) {
            return buildVO(record); // 幂等：已归还或状态终态
        }

        long overdueDays = 0;
        if (record.getDueDate().isBefore(today)) {
            overdueDays = ChronoUnit.DAYS.between(record.getDueDate(), today);
        }
        Book book = bookMapper.findById(record.getBookId());
        BigDecimal fine = BigDecimal.ZERO;
        if (overdueDays > 0) {
            // 超期占用费 0.1 元/天，累计不超过书价
            fine = BorrowRules.FINE_PER_DAY.multiply(BigDecimal.valueOf(overdueDays))
                    .min(BorrowRules.fineCap(book))
                    .setScale(2, RoundingMode.HALF_UP);
        }
        borrowMapper.updateFine(recordId, fine, fine.compareTo(BigDecimal.ZERO) > 0 ? "UNPAID" : "NONE");

        copyMapper.markInStock(record.getCopyId());
        bookMapper.increaseAvailable(record.getBookId());

        String title = book == null ? "图书" : book.getTitle();
        if (overdueDays > 0) {
            // 逾期扣分：每天 2 分、单笔封顶 20 分。每日任务已扣过的天数不重复扣，
            // 归还当天（任务尚未运行或当天刚逾期）在这里补扣差额。
            int targetDeduct = (int) Math.min(20, overdueDays * 2);
            int alreadyDeducted = creditLogMapper.sumPenalty(record.getUserId(), "OVERDUE", recordId);
            int remaining = targetDeduct - alreadyDeducted;
            if (remaining > 0) {
                creditService.changeCredit(record.getUserId(), -remaining, "OVERDUE", recordId, today,
                        "图书逾期扣分（逾期 " + overdueDays + " 天）");
            }
            if (violationMapper.exists("OVERDUE", recordId) == 0) {
                Violation violation = new Violation();
                violation.setUserId(record.getUserId());
                violation.setType("OVERDUE");
                violation.setBizType("BORROW");
                violation.setBizId(recordId);
                violation.setTarget(title);
                violation.setDeduct(targetDeduct);
                violationMapper.insert(violation);
            } else {
                violationMapper.updateDeduct("OVERDUE", recordId, targetDeduct);
            }
            messageService.send(record.getUserId(), "BORROW", "逾期归还",
                    "《" + title + "》逾期 " + overdueDays + " 天归还，产生罚金 " + fine + " 元，请到馆缴纳。",
                    "BORROW", recordId);
        } else {
            creditService.changeCredit(record.getUserId(), 1, "RETURN_ON_TIME", recordId, today, "按时归还《" + title + "》");
            messageService.send(record.getUserId(), "BORROW", "归还成功",
                    "《" + title + "》已归还，感谢按时还书。", "BORROW", recordId);
        }
        return buildVO(borrowMapper.findById(recordId));
    }

    @Transactional(rollbackFor = Exception.class)
    public BorrowVO proxyBorrow(String userNo, String barcode, Long operatorId) {
        SysUser user = userMapper.findByUserNo(userNo);
        if (user == null) {
            throw new BizException(ErrorCode.NOT_FOUND, "读者不存在");
        }
        BookCopy copy = copyMapper.findByBarcode(barcode);
        if (copy == null) {
            throw new BizException(ErrorCode.NOT_FOUND, "条码不存在");
        }
        return borrow(user.getId(), copy.getBookId(), barcode, "ADMIN", operatorId);
    }

    @Transactional(rollbackFor = Exception.class)
    public void handleFine(Long recordId, String action, Long operatorId) {
        BorrowRecord record = borrowMapper.findById(recordId);
        if (record == null) {
            throw new BizException(ErrorCode.NOT_FOUND, "借阅记录不存在");
        }
        if (record.getFineAmount() == null || record.getFineAmount().compareTo(BigDecimal.ZERO) <= 0) {
            throw new BizException(ErrorCode.STATE_INVALID, "该记录没有罚金");
        }
        String status;
        if ("PAID".equalsIgnoreCase(action)) {
            status = "PAID";
        } else if ("WAIVED".equalsIgnoreCase(action)) {
            status = "WAIVED";
        } else {
            throw new BizException(ErrorCode.BAD_REQUEST, "处理方式只能为缴清或免除");
        }
        borrowMapper.updateFine(recordId, record.getFineAmount(), status);
        messageService.send(record.getUserId(), "BORROW", "罚金处理通知",
                "借阅记录 " + record.getRecordNo() + " 的罚金已" + ("PAID".equals(status) ? "缴清" : "免除") + "。",
                "BORROW", recordId);
    }

    private void fillOverdueDays(BorrowVO vo) {
        if (vo.getDueDate() == null) return;
        LocalDate end = vo.getReturnDate() == null ? codeGenerator.today() : vo.getReturnDate();
        if (end.isAfter(vo.getDueDate())) {
            vo.setOverdueDays(ChronoUnit.DAYS.between(vo.getDueDate(), end));
        } else {
            vo.setOverdueDays(0L);
        }
    }

    private BorrowVO buildVO(BorrowRecord record) {
        BorrowVO vo = new BorrowVO();
        vo.setId(record.getId());
        vo.setRecordNo(record.getRecordNo());
        vo.setUserId(record.getUserId());
        vo.setBookId(record.getBookId());
        vo.setCopyId(record.getCopyId());
        vo.setBorrowDate(record.getBorrowDate());
        vo.setDueDate(record.getDueDate());
        vo.setReturnDate(record.getReturnDate());
        vo.setStatus(record.getStatus());
        vo.setRenewCount(record.getRenewCount());
        vo.setFineAmount(record.getFineAmount());
        vo.setFineStatus(record.getFineStatus());
        vo.setChannel(record.getChannel());
        Book book = bookMapper.findById(record.getBookId());
        if (book != null) {
            vo.setBookTitle(book.getTitle());
            vo.setAuthor(book.getAuthor());
        }
        BookCopy copy = copyMapper.findById(record.getCopyId());
        if (copy != null) {
            vo.setBarcode(copy.getBarcode());
        }
        fillOverdueDays(vo);
        return vo;
    }

    private String trim(String s) {
        return s == null ? null : s.trim();
    }
}
