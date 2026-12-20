package com.example.library.entity;

import lombok.Data;

import java.time.LocalTime;

@Data
public class TimeSlot {
    private Integer slotIndex;
    private LocalTime startTime;
    private LocalTime endTime;
}
