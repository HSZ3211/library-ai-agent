package com.example.library.entity;

import lombok.Data;

import java.time.LocalDate;
import java.time.LocalDateTime;

@Data
public class CreditLog {
    private Long id;
    private Long userId;
    private Integer delta;
    private Integer scoreAfter;
    private String bizType;
    private Long bizId;
    private LocalDate bizDate;
    private String reason;
    private LocalDateTime createTime;
}
