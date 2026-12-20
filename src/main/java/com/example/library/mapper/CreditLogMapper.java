package com.example.library.mapper;

import com.example.library.entity.CreditLog;
import org.apache.ibatis.annotations.*;

import java.time.LocalDate;
import java.util.List;

@Mapper
public interface CreditLogMapper {

    @Insert("INSERT INTO credit_log (user_id, delta, score_after, biz_type, biz_id, biz_date, reason, create_time) " +
            "VALUES (#{userId}, #{delta}, #{scoreAfter}, #{bizType}, #{bizId}, #{bizDate}, #{reason}, NOW())")
    int insert(CreditLog log);

    @Select("SELECT COUNT(*) FROM credit_log WHERE user_id = #{userId} AND biz_type = #{bizType} AND biz_id = #{bizId} AND biz_date = #{bizDate}")
    int exists(@Param("userId") Long userId, @Param("bizType") String bizType,
               @Param("bizId") Long bizId, @Param("bizDate") LocalDate bizDate);

    @Select("SELECT COALESCE(SUM(delta), 0) FROM credit_log WHERE user_id = #{userId} AND biz_date = #{bizDate} AND delta > 0")
    int sumPositive(@Param("userId") Long userId, @Param("bizDate") LocalDate bizDate);

    /** 某业务记录已累计扣减的信用分（正数），用于把单次逾期的扣分封顶在 20 分。 */
    @Select("SELECT COALESCE(SUM(-delta), 0) FROM credit_log WHERE user_id = #{userId} AND biz_type = #{bizType} AND biz_id = #{bizId} AND delta < 0")
    int sumPenalty(@Param("userId") Long userId, @Param("bizType") String bizType, @Param("bizId") Long bizId);

    @Select("SELECT * FROM credit_log WHERE user_id = #{userId} ORDER BY id DESC")
    List<CreditLog> listByUser(@Param("userId") Long userId);

    @Select("SELECT * FROM credit_log WHERE user_id = #{userId} ORDER BY id DESC LIMIT #{limit}")
    List<CreditLog> listRecent(@Param("userId") Long userId, @Param("limit") int limit);
}
