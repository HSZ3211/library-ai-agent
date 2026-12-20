package com.example.library.mapper;

import com.example.library.entity.AgentConversation;
import com.example.library.vo.ConversationVO;
import org.apache.ibatis.annotations.*;

import java.util.List;

@Mapper
public interface AgentConversationMapper {

    @Insert("INSERT INTO agent_conversation (user_id, title, status, create_time, update_time) VALUES (#{userId}, #{title}, 1, NOW(), NOW())")
    @Options(useGeneratedKeys = true, keyProperty = "id")
    int insert(AgentConversation conversation);

    @Select("SELECT * FROM agent_conversation WHERE id = #{id} AND status = 1")
    AgentConversation findById(@Param("id") Long id);

    @Select("SELECT c.id, c.title, c.create_time, c.update_time, " +
            "(SELECT COUNT(*) FROM agent_message m WHERE m.conversation_id = c.id) AS message_count " +
            "FROM agent_conversation c WHERE c.user_id = #{userId} AND c.status = 1 ORDER BY c.update_time DESC")
    List<ConversationVO> listMy(@Param("userId") Long userId);

    @Update("UPDATE agent_conversation SET update_time = NOW() WHERE id = #{id}")
    int touch(@Param("id") Long id);

    @Update("UPDATE agent_conversation SET title = #{title}, update_time = NOW() WHERE id = #{id}")
    int updateTitle(@Param("id") Long id, @Param("title") String title);

    @Update("UPDATE agent_conversation SET status = 0, update_time = NOW() WHERE id = #{id} AND user_id = #{userId}")
    int softDelete(@Param("id") Long id, @Param("userId") Long userId);
}
