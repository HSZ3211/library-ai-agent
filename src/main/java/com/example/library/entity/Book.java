package com.example.library.entity;

import lombok.Data;

import java.math.BigDecimal;
import java.time.LocalDateTime;

@Data
public class Book {
    private Long id;
    private String isbn;
    private String title;
    private String author;
    private String publisher;
    private String category;
    private Integer publishYear;
    /** 书价（元），用于超期占用费封顶“累计不超过书价” */
    private BigDecimal price;
    private Integer totalCopies;
    private Integer availableCopies;
    private String location;
    private String summary;
    private Integer status;
    private LocalDateTime createTime;
    private LocalDateTime updateTime;
}
