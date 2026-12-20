package com.example.library.vo;

import lombok.Data;

import java.time.LocalDate;
import java.time.LocalDateTime;
import java.util.List;

@Data
public class ProposalVO {
    private String proposalId;
    private Long roomId;
    private String roomName;
    private Long seatId;
    private String seatNo;
    private LocalDate date;
    private Integer startSlot;
    private Integer endSlot;
    private LocalDateTime startTime;
    private LocalDateTime endTime;
    private List<AlternativesVO> alternatives;
    private String status;
    private LocalDateTime expiresAt;
    private Long reservationId;
    private String reservationNo;
    private String checkinCode;
}
