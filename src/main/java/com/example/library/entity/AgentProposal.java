package com.example.library.entity;

import lombok.Data;

import java.time.LocalDate;
import java.time.LocalDateTime;

@Data
public class AgentProposal {
    private String id;
    private Long userId;
    private Long conversationId;
    private Long roomId;
    private Long seatId;
    private LocalDate reserveDate;
    private Integer startSlot;
    private Integer endSlot;
    private String status;
    private String alternativesJson;
    private Long reservationId;
    private LocalDateTime expiresAt;
    private LocalDateTime createTime;
}
