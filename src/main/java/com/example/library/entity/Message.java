package com.example.library.entity;

import lombok.Data;

import java.time.LocalDateTime;

@Data
public class Message {
    private Long id;
    private Long userId;
    private String type;
    private String title;
    private String content;
    private Integer readFlag;
    private String bizType;
    private Long bizId;
    private LocalDateTime createTime;
}
