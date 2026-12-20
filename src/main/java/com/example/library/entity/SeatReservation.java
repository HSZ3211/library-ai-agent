package com.example.library.entity;

import lombok.Data;

import java.time.LocalDate;
import java.time.LocalDateTime;

@Data
public class SeatReservation {
    private Long id;
    private String reservationNo;
    private Long userId;
    private Long roomId;
    private Long seatId;
    private LocalDate reserveDate;
    private Integer startSlot;
    private Integer endSlot;
    private LocalDateTime startTime;
    private LocalDateTime endTime;
    private String status;
    private String checkinCode;
    private LocalDateTime checkinTime;
    private LocalDateTime cancelTime;
    private Integer remindSent;
    private LocalDateTime createTime;
    private LocalDateTime updateTime;
}
