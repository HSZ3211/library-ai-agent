package com.example.library.service;

import com.example.library.entity.Book;
import com.example.library.entity.SysUser;

import java.math.BigDecimal;

/**
 * 借阅规则常量与计算（依据《马鞍山学院图书馆读者管理办法》）。
 *
 * <ul>
 *   <li>读者类型：本科生 UNDERGRAD / 研究生 GRADUATE / 教职工 STAFF</li>
 *   <li>本科生：最多 10 册，文学类最多 3 册，借期 30 天</li>
 *   <li>研究生、教职工：最多 20 册，文学类最多 5 册，借期 90 天；文学类借期 30 天</li>
 *   <li>续借：期限 30 天，须在到期前 10 天内办理，文学类图书不得续借</li>
 *   <li>超期占用费：0.1 元/天，累计不超过书价；欠款达 1 元（学生）/ 5 元（教职工）锁定借阅权限</li>
 * </ul>
 */
public final class BorrowRules {

    public static final String UNDERGRAD = "UNDERGRAD";
    public static final String GRADUATE = "GRADUATE";
    public static final String STAFF = "STAFF";
    public static final String LITERATURE_CATEGORY = "文学";

    public static final int RENEW_DAYS = 30;
    public static final int RENEW_WINDOW_DAYS = 10;
    public static final BigDecimal FINE_PER_DAY = new BigDecimal("0.10");
    /** 图书未维护书价（price<=0）时的兜底封顶值。 */
    public static final BigDecimal DEFAULT_FINE_CAP = new BigDecimal("20.00");

    private BorrowRules() {
    }

    public static String readerTypeOf(SysUser user) {
        if (user == null) {
            return UNDERGRAD;
        }
        String type = user.getReaderType();
        if (GRADUATE.equals(type) || STAFF.equals(type) || UNDERGRAD.equals(type)) {
            return type;
        }
        // 未显式标注读者类型时按角色兜底：馆员/管理员视为教职工
        if ("LIBRARIAN".equals(user.getRole()) || "ADMIN".equals(user.getRole())) {
            return STAFF;
        }
        return UNDERGRAD;
    }

    public static boolean isLiterature(Book book) {
        return book != null && LITERATURE_CATEGORY.equals(book.getCategory());
    }

    public static int maxTotalBorrows(String readerType) {
        return UNDERGRAD.equals(readerType) ? 10 : 20;
    }

    public static int maxLiteratureBorrows(String readerType) {
        return UNDERGRAD.equals(readerType) ? 3 : 5;
    }

    public static int loanDays(String readerType, Book book) {
        if (UNDERGRAD.equals(readerType)) {
            return 30;
        }
        return isLiterature(book) ? 30 : 90;
    }

    /** 欠款锁定阈值：学生读者（本科/研究生）1 元，教职工 5 元。 */
    public static BigDecimal fineLockThreshold(String readerType) {
        return STAFF.equals(readerType) ? new BigDecimal("5.00") : new BigDecimal("1.00");
    }

    /** 单本罚金封顶：书价；未维护书价时使用兜底值。 */
    public static BigDecimal fineCap(Book book) {
        if (book != null && book.getPrice() != null && book.getPrice().signum() > 0) {
            return book.getPrice();
        }
        return DEFAULT_FINE_CAP;
    }
}
