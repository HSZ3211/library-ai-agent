package com.example.library.mapper;

import com.example.library.entity.Message;
import org.apache.ibatis.annotations.*;

import java.util.List;

@Mapper
public interface MessageMapper {

    @Insert("INSERT INTO message (user_id, type, title, content, read_flag, biz_type, biz_id, create_time) " +
            "VALUES (#{userId}, #{type}, #{title}, #{content}, 0, #{bizType}, #{bizId}, NOW())")
    int insert(Message message);

    @Select("<script>SELECT * FROM message WHERE user_id = #{userId} " +
            "<if test='type != null and type != \"\"'>AND type = #{type} </if>" +
            "<if test='readFlag != null'>AND read_flag = #{readFlag} </if>" +
            "ORDER BY id DESC LIMIT #{size} OFFSET #{offset}</script>")
    List<Message> list(@Param("userId") Long userId, @Param("type") String type, @Param("readFlag") Integer readFlag,
                       @Param("size") int size, @Param("offset") int offset);

    @Select("<script>SELECT COUNT(*) FROM message WHERE user_id = #{userId} " +
            "<if test='type != null and type != \"\"'>AND type = #{type} </if>" +
            "<if test='readFlag != null'>AND read_flag = #{readFlag} </if>" +
            "</script>")
    long count(@Param("userId") Long userId, @Param("type") String type, @Param("readFlag") Integer readFlag);

    @Select("SELECT COUNT(*) FROM message WHERE user_id = #{userId} AND read_flag = 0")
    int unreadCount(@Param("userId") Long userId);

    @Update("UPDATE message SET read_flag = 1 WHERE id = #{id} AND user_id = #{userId}")
    int markRead(@Param("id") Long id, @Param("userId") Long userId);

    @Update("UPDATE message SET read_flag = 1 WHERE user_id = #{userId} AND read_flag = 0")
    int markAllRead(@Param("userId") Long userId);
}
