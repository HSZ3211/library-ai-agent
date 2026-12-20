package com.example.library.mapper;

import com.example.library.entity.AgentProposal;
import org.apache.ibatis.annotations.*;

@Mapper
public interface AgentProposalMapper {

    @Insert("INSERT INTO agent_proposal (id, user_id, conversation_id, room_id, seat_id, reserve_date, start_slot, end_slot, " +
            "status, alternatives_json, expires_at, create_time) VALUES (#{id}, #{userId}, #{conversationId}, #{roomId}, #{seatId}, " +
            "#{reserveDate}, #{startSlot}, #{endSlot}, #{status}, #{alternativesJson}, #{expiresAt}, NOW())")
    int insert(AgentProposal proposal);

    @Select("SELECT * FROM agent_proposal WHERE id = #{id}")
    AgentProposal findById(@Param("id") String id);

    @Select("SELECT * FROM agent_proposal WHERE id = #{id} FOR UPDATE")
    AgentProposal findForUpdate(@Param("id") String id);

    @Update("UPDATE agent_proposal SET status = #{status} WHERE id = #{id}")
    int updateStatus(@Param("id") String id, @Param("status") String status);

    @Update("UPDATE agent_proposal SET status = 'CONFIRMED', reservation_id = #{reservationId} WHERE id = #{id}")
    int markConfirmed(@Param("id") String id, @Param("reservationId") Long reservationId);

    @Update("UPDATE agent_proposal SET alternatives_json = #{alternativesJson} WHERE id = #{id}")
    int updateAlternatives(@Param("id") String id, @Param("alternativesJson") String alternativesJson);
}
