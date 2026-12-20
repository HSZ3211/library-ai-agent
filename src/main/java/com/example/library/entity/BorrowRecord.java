package com.example.library.entity;

import lombok.Data;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.LocalDateTime;

@Data
public class BorrowRecord {
    private Long id;
    private String recordNo;
    private Long userId;
    private Long bookId;
    private Long copyId;
    private LocalDate borrowDate;
    private LocalDate dueDate;
    private LocalDate returnDate;
    private String status;
    private Integer renewCount;
    private BigDecimal fineAmount;
    private String fineStatus;
    private String channel;
    private Long operatorId;
    private LocalDateTime createTime;
    private LocalDateTime updateTime;
}
