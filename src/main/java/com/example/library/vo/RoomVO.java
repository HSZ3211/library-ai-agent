package com.example.library.vo;

import lombok.Data;

import java.time.LocalTime;

@Data
public class RoomVO {
    private Long id;
    private String name;
    private String shortName;
    private String building;
    private Integer floor;
    private LocalTime openStart;
    private LocalTime openEnd;
    private Integer rowCount;
    private Integer colCount;
    private Integer status;
    private Integer totalSeats;
    private Integer availableSeats;
    private Integer openSlotStart;
    private Integer openSlotEnd;
}
