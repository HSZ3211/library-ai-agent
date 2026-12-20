package com.example.library.entity;

import lombok.Data;

import java.time.LocalDate;

@Data
public class SeatReservationSlot {
    private Long id;
    private Long reservationId;
    private Long seatId;
    private LocalDate reserveDate;
    private Integer slotIndex;
}
