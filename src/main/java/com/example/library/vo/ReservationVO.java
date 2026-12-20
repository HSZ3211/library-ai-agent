package com.example.library.vo;

import lombok.Data;

import java.time.LocalDate;
import java.time.LocalDateTime;

@Data
public class ReservationVO {
    private Long id;
    private String reservationNo;
    private Long userId;
    private String userName;
    private String userNo;
    private Long roomId;
    private String roomName;
    private Long seatId;
    private String seatNo;
    private LocalDate reserveDate;
    private Integer startSlot;
    private Integer endSlot;
    private LocalDateTime startTime;
    private LocalDateTime endTime;
    private String status;
    private String checkinCode;
    private LocalDateTime checkinTime;
    private LocalDateTime cancelTime;
    private LocalDateTime createTime;
}
