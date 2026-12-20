package com.example.library.entity;

import lombok.Data;

import java.time.LocalDateTime;

@Data
public class BookCopy {
    private Long id;
    private Long bookId;
    private String barcode;
    private String location;
    private Integer status;
    private LocalDateTime createTime;
    private LocalDateTime updateTime;
}
