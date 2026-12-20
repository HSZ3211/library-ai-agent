package com.example.library.entity;

import lombok.Data;

import java.time.LocalDateTime;

@Data
public class Notice {
    private Long id;
    private String title;
    private String type;
    private String content;
    private Long publisherId;
    private Integer status;
    private LocalDateTime publishTime;
    private LocalDateTime createTime;
}
