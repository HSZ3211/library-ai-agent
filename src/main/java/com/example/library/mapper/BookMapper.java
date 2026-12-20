package com.example.library.mapper;

import com.example.library.entity.Book;
import org.apache.ibatis.annotations.*;

import java.util.List;

@Mapper
public interface BookMapper {

    @Select("<script>SELECT * FROM book WHERE status = 1 " +
            "<if test='keyword != null and keyword != \"\"'>AND (title LIKE CONCAT('%', #{keyword}, '%') OR author LIKE CONCAT('%', #{keyword}, '%') OR isbn LIKE CONCAT('%', #{keyword}, '%')) </if>" +
            "<if test='category != null and category != \"\"'>AND category = #{category} </if>" +
            "<if test='availableOnly != null and availableOnly'>AND available_copies &gt; 0 </if>" +
            "ORDER BY id LIMIT #{size} OFFSET #{offset}</script>")
    List<Book> search(@Param("keyword") String keyword, @Param("category") String category,
                      @Param("availableOnly") Boolean availableOnly, @Param("offset") int offset, @Param("size") int size);

    @Select("<script>SELECT COUNT(*) FROM book WHERE status = 1 " +
            "<if test='keyword != null and keyword != \"\"'>AND (title LIKE CONCAT('%', #{keyword}, '%') OR author LIKE CONCAT('%', #{keyword}, '%') OR isbn LIKE CONCAT('%', #{keyword}, '%')) </if>" +
            "<if test='category != null and category != \"\"'>AND category = #{category} </if>" +
            "<if test='availableOnly != null and availableOnly'>AND available_copies &gt; 0 </if>" +
            "</script>")
    long countSearch(@Param("keyword") String keyword, @Param("category") String category,
                     @Param("availableOnly") Boolean availableOnly);

    @Select("<script>SELECT * FROM book WHERE 1=1 " +
            "<if test='keyword != null and keyword != \"\"'>AND (title LIKE CONCAT('%', #{keyword}, '%') OR author LIKE CONCAT('%', #{keyword}, '%') OR isbn LIKE CONCAT('%', #{keyword}, '%')) </if>" +
            "<if test='category != null and category != \"\"'>AND category = #{category} </if>" +
            "<if test='status != null'>AND status = #{status} </if>" +
            "ORDER BY id DESC LIMIT #{size} OFFSET #{offset}</script>")
    List<Book> adminSearch(@Param("keyword") String keyword, @Param("category") String category,
                           @Param("status") Integer status, @Param("offset") int offset, @Param("size") int size);

    @Select("<script>SELECT COUNT(*) FROM book WHERE 1=1 " +
            "<if test='keyword != null and keyword != \"\"'>AND (title LIKE CONCAT('%', #{keyword}, '%') OR author LIKE CONCAT('%', #{keyword}, '%') OR isbn LIKE CONCAT('%', #{keyword}, '%')) </if>" +
            "<if test='category != null and category != \"\"'>AND category = #{category} </if>" +
            "<if test='status != null'>AND status = #{status} </if>" +
            "</script>")
    long countAdminSearch(@Param("keyword") String keyword, @Param("category") String category,
                          @Param("status") Integer status);

    @Select("SELECT * FROM book WHERE id = #{id}")
    Book findById(@Param("id") Long id);

    @Select("SELECT DISTINCT category FROM book WHERE status = 1 ORDER BY category")
    List<String> listCategories();

    @Insert("INSERT INTO book (isbn, title, author, publisher, category, publish_year, price, total_copies, available_copies, location, summary, status, create_time, update_time) " +
            "VALUES (#{isbn}, #{title}, #{author}, #{publisher}, #{category}, #{publishYear}, #{price}, 0, 0, #{location}, #{summary}, #{status}, NOW(), NOW())")
    @Options(useGeneratedKeys = true, keyProperty = "id")
    int insert(Book book);

    @Update("UPDATE book SET isbn=#{isbn}, title=#{title}, author=#{author}, publisher=#{publisher}, category=#{category}, " +
            "publish_year=#{publishYear}, price=#{price}, location=#{location}, summary=#{summary}, update_time=NOW() WHERE id=#{id}")
    int update(Book book);

    @Update("UPDATE book SET status = #{status}, update_time = NOW() WHERE id = #{id}")
    int updateStatus(@Param("id") Long id, @Param("status") int status);

    @Update("UPDATE book SET available_copies = available_copies - 1, update_time = NOW() WHERE id = #{id} AND available_copies > 0")
    int decreaseAvailable(@Param("id") Long id);

    @Update("UPDATE book SET available_copies = available_copies + 1, update_time = NOW() WHERE id = #{id} AND available_copies < total_copies")
    int increaseAvailable(@Param("id") Long id);

    @Update("UPDATE book SET total_copies = total_copies + 1, available_copies = available_copies + 1, update_time = NOW() WHERE id = #{id}")
    int increaseTotal(@Param("id") Long id);

    @Update("UPDATE book SET total_copies = GREATEST(0, total_copies - 1), available_copies = GREATEST(0, available_copies - 1), update_time = NOW() WHERE id = #{id}")
    int decreaseTotal(@Param("id") Long id);

    @Select("SELECT COUNT(*) FROM book WHERE status = 1")
    long countActive();
}
