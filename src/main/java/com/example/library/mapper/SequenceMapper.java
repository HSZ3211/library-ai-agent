package com.example.library.mapper;

import org.apache.ibatis.annotations.*;

import java.time.LocalDate;

@Mapper
public interface SequenceMapper {

    @Select("SELECT seq_val FROM sys_sequence WHERE biz_type = #{bizType} AND seq_date = #{date} FOR UPDATE")
    Integer selectForUpdate(@Param("bizType") String bizType, @Param("date") LocalDate date);

    @Insert("INSERT INTO sys_sequence (biz_type, seq_date, seq_val) VALUES (#{bizType}, #{date}, 1)")
    int insert(@Param("bizType") String bizType, @Param("date") LocalDate date);

    @Update("UPDATE sys_sequence SET seq_val = seq_val + 1 WHERE biz_type = #{bizType} AND seq_date = #{date}")
    int increment(@Param("bizType") String bizType, @Param("date") LocalDate date);
}
