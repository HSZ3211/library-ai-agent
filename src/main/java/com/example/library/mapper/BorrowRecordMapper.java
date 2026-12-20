package com.example.library.mapper;

import com.example.library.entity.BorrowRecord;
import com.example.library.vo.BorrowVO;
import org.apache.ibatis.annotations.*;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.List;
import java.util.Map;

@Mapper
public interface BorrowRecordMapper {

    @Insert("INSERT INTO borrow_record (record_no, user_id, book_id, copy_id, borrow_date, due_date, status, renew_count, fine_amount, fine_status, channel, operator_id, create_time, update_time) " +
            "VALUES (#{recordNo}, #{userId}, #{bookId}, #{copyId}, #{borrowDate}, #{dueDate}, #{status}, 0, 0, 'NONE', #{channel}, #{operatorId}, NOW(), NOW())")
    @Options(useGeneratedKeys = true, keyProperty = "id")
    int insert(BorrowRecord record);

    @Select("SELECT * FROM borrow_record WHERE id = #{id}")
    BorrowRecord findById(@Param("id") Long id);

    @Select("<script>SELECT r.id, r.record_no, r.user_id, r.book_id, r.copy_id, r.borrow_date, r.due_date, r.return_date, " +
            "r.status, r.renew_count, r.fine_amount, r.fine_status, r.channel, " +
            "b.title AS book_title, b.author AS author, c.barcode AS barcode " +
            "FROM borrow_record r LEFT JOIN book b ON b.id = r.book_id LEFT JOIN book_copy c ON c.id = r.copy_id " +
            "WHERE r.user_id = #{userId} " +
            "<if test='status != null and status != \"\"'>AND r.status = #{status} </if>" +
            "ORDER BY r.id DESC</script>")
    List<BorrowVO> listMy(@Param("userId") Long userId, @Param("status") String status);

    @Select("<script>SELECT r.id, r.record_no, r.user_id, r.book_id, r.copy_id, r.borrow_date, r.due_date, r.return_date, " +
            "r.status, r.renew_count, r.fine_amount, r.fine_status, r.channel, " +
            "b.title AS book_title, b.author AS author, c.barcode AS barcode, u.real_name AS user_name, u.user_no AS user_no " +
            "FROM borrow_record r LEFT JOIN book b ON b.id = r.book_id LEFT JOIN book_copy c ON c.id = r.copy_id " +
            "LEFT JOIN sys_user u ON u.id = r.user_id WHERE 1=1 " +
            "<if test='status != null and status != \"\"'>AND r.status = #{status} </if>" +
            "<if test='keyword != null and keyword != \"\"'>AND (b.title LIKE CONCAT('%', #{keyword}, '%') OR r.record_no LIKE CONCAT('%', #{keyword}, '%') OR u.user_no LIKE CONCAT('%', #{keyword}, '%') OR u.real_name LIKE CONCAT('%', #{keyword}, '%')) </if>" +
            "ORDER BY r.id DESC LIMIT #{size} OFFSET #{offset}</script>")
    List<BorrowVO> listAdmin(@Param("status") String status, @Param("keyword") String keyword,
                             @Param("offset") int offset, @Param("size") int size);

    @Select("<script>SELECT COUNT(*) FROM borrow_record r LEFT JOIN book b ON b.id = r.book_id " +
            "LEFT JOIN sys_user u ON u.id = r.user_id WHERE 1=1 " +
            "<if test='status != null and status != \"\"'>AND r.status = #{status} </if>" +
            "<if test='keyword != null and keyword != \"\"'>AND (b.title LIKE CONCAT('%', #{keyword}, '%') OR r.record_no LIKE CONCAT('%', #{keyword}, '%') OR u.user_no LIKE CONCAT('%', #{keyword}, '%') OR u.real_name LIKE CONCAT('%', #{keyword}, '%')) </if>" +
            "</script>")
    long countAdmin(@Param("status") String status, @Param("keyword") String keyword);

    @Select("SELECT COUNT(*) FROM borrow_record WHERE user_id = #{userId} AND status IN ('BORROWED','OVERDUE')")
    int countActive(@Param("userId") Long userId);

    @Select("SELECT COUNT(*) FROM borrow_record WHERE user_id = #{userId} AND status = 'OVERDUE'")
    int countOverdue(@Param("userId") Long userId);

    @Select("SELECT COUNT(*) FROM borrow_record WHERE user_id = #{userId} AND fine_status = 'UNPAID' AND fine_amount > 0")
    int countUnpaidFine(@Param("userId") Long userId);

    @Select("SELECT COALESCE(SUM(fine_amount), 0) FROM borrow_record WHERE user_id = #{userId} AND fine_status = 'UNPAID'")
    BigDecimal sumUnpaidFine(@Param("userId") Long userId);

    @Update("UPDATE borrow_record SET status = 'RETURNED', return_date = #{returnDate}, update_time = NOW() " +
            "WHERE id = #{id} AND status IN ('BORROWED','OVERDUE')")
    int markReturned(@Param("id") Long id, @Param("returnDate") LocalDate returnDate);

    @Update("UPDATE borrow_record SET fine_amount = #{fine}, fine_status = #{fineStatus}, update_time = NOW() WHERE id = #{id}")
    int updateFine(@Param("id") Long id, @Param("fine") BigDecimal fine, @Param("fineStatus") String fineStatus);

    @Update("UPDATE borrow_record SET due_date = #{dueDate}, renew_count = renew_count + 1, update_time = NOW() " +
            "WHERE id = #{id} AND status = 'BORROWED'")
    int renew(@Param("id") Long id, @Param("dueDate") LocalDate dueDate);

    @Select("SELECT COUNT(*) FROM borrow_record r JOIN book b ON b.id = r.book_id " +
            "WHERE r.user_id = #{userId} AND r.status IN ('BORROWED','OVERDUE') AND b.category = #{category}")
    int countActiveByCategory(@Param("userId") Long userId, @Param("category") String category);

    @Select("SELECT * FROM borrow_record WHERE status = 'BORROWED' AND due_date < CURRENT_DATE")
    List<BorrowRecord> listBorrowedOverdue();

    /** 所有已到期且尚未归还的记录（含已标记 OVERDUE 的），用于每日逾期扣分。 */
    @Select("SELECT * FROM borrow_record WHERE status IN ('BORROWED','OVERDUE') AND due_date < CURRENT_DATE")
    List<BorrowRecord> listOverdueUnreturned();

    @Update("UPDATE borrow_record SET status = 'OVERDUE', update_time = NOW() WHERE id = #{id} AND status = 'BORROWED'")
    int markOverdue(@Param("id") Long id);

    @Select("SELECT COUNT(*) FROM borrow_record WHERE borrow_date = CURRENT_DATE")
    long countTodayBorrowed();

    @Select("SELECT COUNT(*) FROM borrow_record WHERE status IN ('BORROWED','OVERDUE')")
    long countActiveAll();

    @Select("SELECT borrow_date, COUNT(*) AS cnt FROM borrow_record WHERE borrow_date >= #{start} GROUP BY borrow_date ORDER BY borrow_date")
    List<Map<String, Object>> borrowTrend(@Param("start") LocalDate start);

    @Select("SELECT COUNT(*) FROM borrow_record WHERE status = 'OVERDUE'")
    long countOverdueAll();

    @Select("SELECT COUNT(*) FROM borrow_record WHERE user_id = #{userId} AND status IN ('BORROWED','OVERDUE') AND copy_id = #{copyId}")
    int countActiveByCopy(@Param("userId") Long userId, @Param("copyId") Long copyId);
}
