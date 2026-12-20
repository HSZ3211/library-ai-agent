package com.example.library.entity;

import lombok.Data;

import java.time.LocalDateTime;

@Data
public class Seat {
    private Long id;
    private Long roomId;
    private String seatNo;
    private Integer rowNo;
    private Integer colNo;
    private Integer status;
    private LocalDateTime createTime;
    private LocalDateTime updateTime;
}
