package com.example.library.mapper;

import com.example.library.entity.SysUser;
import org.apache.ibatis.annotations.*;

import java.util.List;

@Mapper
public interface UserMapper {

    @Select("SELECT * FROM sys_user WHERE user_no = #{userNo}")
    SysUser findByUserNo(@Param("userNo") String userNo);

    @Select("SELECT * FROM sys_user WHERE id = #{id}")
    SysUser findById(@Param("id") Long id);

    @Select("SELECT * FROM sys_user WHERE id = #{id} FOR UPDATE")
    SysUser selectForUpdate(@Param("id") Long id);

    @Update("UPDATE sys_user SET last_login_time = NOW() WHERE id = #{id}")
    int updateLastLogin(@Param("id") Long id);

    @Update("UPDATE sys_user SET password = #{password}, update_time = NOW() WHERE id = #{id}")
    int updatePassword(@Param("id") Long id, @Param("password") String password);

    @Update("UPDATE sys_user SET credit_score = LEAST(100, GREATEST(0, credit_score + #{delta})), update_time = NOW() WHERE id = #{id}")
    int adjustCredit(@Param("id") Long id, @Param("delta") int delta);

    @Update("UPDATE sys_user SET status = #{status}, update_time = NOW() WHERE id = #{id}")
    int updateStatus(@Param("id") Long id, @Param("status") int status);

    @Select("<script>SELECT * FROM sys_user WHERE 1=1 " +
            "<if test='keyword != null and keyword != \"\"'>AND (user_no LIKE CONCAT('%', #{keyword}, '%') OR real_name LIKE CONCAT('%', #{keyword}, '%')) </if>" +
            "<if test='role != null and role != \"\"'>AND role = #{role} </if>" +
            "ORDER BY id LIMIT #{size} OFFSET #{offset}</script>")
    List<SysUser> search(@Param("keyword") String keyword, @Param("role") String role,
                         @Param("offset") int offset, @Param("size") int size);

    @Select("<script>SELECT COUNT(*) FROM sys_user WHERE 1=1 " +
            "<if test='keyword != null and keyword != \"\"'>AND (user_no LIKE CONCAT('%', #{keyword}, '%') OR real_name LIKE CONCAT('%', #{keyword}, '%')) </if>" +
            "<if test='role != null and role != \"\"'>AND role = #{role} </if>" +
            "</script>")
    long countSearch(@Param("keyword") String keyword, @Param("role") String role);

    @Select("SELECT COUNT(*) FROM sys_user WHERE status = 1")
    long countActive();
}
