package com.example.library.mapper;

import com.example.library.entity.AgentActionLog;
import org.apache.ibatis.annotations.*;

import java.util.List;

@Mapper
public interface AgentActionLogMapper {

    @Insert("INSERT INTO agent_action_log (user_id, conversation_id, trace_id, tool_name, request_json, response_json, success, latency_ms, create_time) " +
            "VALUES (#{userId}, #{conversationId}, #{traceId}, #{toolName}, #{requestJson}, #{responseJson}, #{success}, #{latencyMs}, NOW())")
    int insert(AgentActionLog log);

    @Select("<script>SELECT * FROM agent_action_log WHERE 1=1 " +
            "<if test='toolName != null and toolName != \"\"'>AND tool_name = #{toolName} </if>" +
            "ORDER BY id DESC LIMIT #{size} OFFSET #{offset}</script>")
    List<AgentActionLog> list(@Param("toolName") String toolName, @Param("offset") int offset, @Param("size") int size);

    @Select("<script>SELECT COUNT(*) FROM agent_action_log WHERE 1=1 " +
            "<if test='toolName != null and toolName != \"\"'>AND tool_name = #{toolName} </if>" +
            "</script>")
    long count(@Param("toolName") String toolName);

    @Select("SELECT COUNT(*) FROM agent_action_log")
    long countAll();

    @Select("SELECT SUM(CASE WHEN success = 1 THEN 1 ELSE 0 END) FROM agent_action_log")
    Long countSuccess();
}
