package com.example.library.entity;

import lombok.Data;

import java.time.LocalDateTime;
import java.time.LocalTime;

@Data
public class SeatRoom {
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
    private LocalDateTime createTime;
    private LocalDateTime updateTime;
}
