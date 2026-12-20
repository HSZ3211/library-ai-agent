package com.example.library.mapper;

import com.example.library.entity.AgentMessage;
import org.apache.ibatis.annotations.*;

import java.util.List;

@Mapper
public interface AgentMessageMapper {

    @Insert("INSERT INTO agent_message (conversation_id, role, content, citations_json, tool_calls_json, proposal_json, trace_id, create_time) " +
            "VALUES (#{conversationId}, #{role}, #{content}, #{citationsJson}, #{toolCallsJson}, #{proposalJson}, #{traceId}, NOW())")
    @Options(useGeneratedKeys = true, keyProperty = "id")
    int insert(AgentMessage message);

    @Select("SELECT * FROM agent_message WHERE conversation_id = #{conversationId} ORDER BY id")
    List<AgentMessage> listByConversation(@Param("conversationId") Long conversationId);
}
