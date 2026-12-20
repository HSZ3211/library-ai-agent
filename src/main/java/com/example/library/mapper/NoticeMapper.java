package com.example.library.mapper;

import com.example.library.entity.Notice;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import org.apache.ibatis.annotations.Select;

import java.util.List;

@Mapper
public interface NoticeMapper {

    @Select("SELECT * FROM notice WHERE status = 1 ORDER BY publish_time DESC, id DESC")
    List<Notice> listPublished();

    @Select("SELECT * FROM notice WHERE id = #{id} AND status = 1")
    Notice findPublishedById(@Param("id") Long id);

    @Select("SELECT * FROM notice ORDER BY id DESC")
    List<Notice> listAll();
}
