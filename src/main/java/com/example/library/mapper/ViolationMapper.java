package com.example.library.mapper;

import com.example.library.entity.Violation;
import org.apache.ibatis.annotations.*;

import java.util.List;

@Mapper
public interface ViolationMapper {

    @Insert("INSERT INTO violation (user_id, type, biz_type, biz_id, target, deduct, status, create_time) " +
            "VALUES (#{userId}, #{type}, #{bizType}, #{bizId}, #{target}, #{deduct}, 'PENDING', NOW())")
    @Options(useGeneratedKeys = true, keyProperty = "id")
    int insert(Violation violation);

    @Select("SELECT COUNT(*) FROM violation WHERE type = #{type} AND biz_id = #{bizId}")
    int exists(@Param("type") String type, @Param("bizId") Long bizId);

    @Update("UPDATE violation SET deduct = #{deduct} WHERE type = #{type} AND biz_id = #{bizId}")
    int updateDeduct(@Param("type") String type, @Param("bizId") Long bizId, @Param("deduct") int deduct);

    @Select("SELECT * FROM violation WHERE id = #{id}")
    Violation findById(@Param("id") Long id);

    @Select("<script>SELECT v.*, u.real_name AS user_name, u.user_no AS user_no FROM violation v LEFT JOIN sys_user u ON u.id = v.user_id WHERE 1=1 " +
            "<if test='status != null and status != \"\"'>AND v.status = #{status} </if>" +
            "<if test='keyword != null and keyword != \"\"'>AND (u.user_no LIKE CONCAT('%', #{keyword}, '%') OR u.real_name LIKE CONCAT('%', #{keyword}, '%')) </if>" +
            "ORDER BY v.id DESC LIMIT #{size} OFFSET #{offset}</script>")
    List<Violation> list(@Param("status") String status, @Param("keyword") String keyword,
                         @Param("offset") int offset, @Param("size") int size);

    @Select("<script>SELECT COUNT(*) FROM violation v LEFT JOIN sys_user u ON u.id = v.user_id WHERE 1=1 " +
            "<if test='status != null and status != \"\"'>AND v.status = #{status} </if>" +
            "<if test='keyword != null and keyword != \"\"'>AND (u.user_no LIKE CONCAT('%', #{keyword}, '%') OR u.real_name LIKE CONCAT('%', #{keyword}, '%')) </if>" +
            "</script>")
    long count(@Param("status") String status, @Param("keyword") String keyword);

    @Update("UPDATE violation SET status = #{status}, handler_id = #{handlerId}, handle_time = NOW(), handle_remark = #{remark} WHERE id = #{id}")
    int handle(@Param("id") Long id, @Param("status") String status, @Param("handlerId") Long handlerId, @Param("remark") String remark);
}
