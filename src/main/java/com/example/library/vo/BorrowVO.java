package com.example.library.vo;

import lombok.Data;

import java.math.BigDecimal;
import java.time.LocalDate;

@Data
public class BorrowVO {
    private Long id;
    private String recordNo;
    private Long userId;
    private String userName;
    private String userNo;
    private Long bookId;
    private Long copyId;
    private String bookTitle;
    private String author;
    private String barcode;
    private LocalDate borrowDate;
    private LocalDate dueDate;
    private LocalDate returnDate;
    private String status;
    private Integer renewCount;
    private BigDecimal fineAmount;
    private String fineStatus;
    private String channel;
    private Long overdueDays;
}
