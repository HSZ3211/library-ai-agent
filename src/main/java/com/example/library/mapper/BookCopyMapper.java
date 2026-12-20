package com.example.library.mapper;

import com.example.library.entity.BookCopy;
import org.apache.ibatis.annotations.*;

import java.util.List;

@Mapper
public interface BookCopyMapper {

    @Select("SELECT * FROM book_copy WHERE book_id = #{bookId} ORDER BY id")
    List<BookCopy> listByBook(@Param("bookId") Long bookId);

    @Select("SELECT * FROM book_copy WHERE id = #{id}")
    BookCopy findById(@Param("id") Long id);

    @Select("SELECT * FROM book_copy WHERE barcode = #{barcode}")
    BookCopy findByBarcode(@Param("barcode") String barcode);

    @Select("SELECT * FROM book_copy WHERE book_id = #{bookId} AND status = 0 ORDER BY id LIMIT 1")
    BookCopy selectAvailableOne(@Param("bookId") Long bookId);

    @Select("SELECT COUNT(*) FROM book_copy WHERE book_id = #{bookId}")
    int countByBook(@Param("bookId") Long bookId);

    @Update("UPDATE book_copy SET status = 1, update_time = NOW() WHERE id = #{id} AND status = 0")
    int markBorrowed(@Param("id") Long id);

    @Update("UPDATE book_copy SET status = 0, update_time = NOW() WHERE id = #{id} AND status = 1")
    int markInStock(@Param("id") Long id);

    @Update("UPDATE book_copy SET status = #{status}, location = #{location}, update_time = NOW() WHERE id = #{id}")
    int update(@Param("id") Long id, @Param("status") int status, @Param("location") String location);

    @Insert("INSERT INTO book_copy (book_id, barcode, location, status, create_time, update_time) VALUES (#{bookId}, #{barcode}, #{location}, #{status}, NOW(), NOW())")
    @Options(useGeneratedKeys = true, keyProperty = "id")
    int insert(BookCopy copy);

    @Delete("DELETE FROM book_copy WHERE id = #{id}")
    int delete(@Param("id") Long id);
}
