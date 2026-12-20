package com.example.library.entity;

import lombok.Data;

import java.time.LocalDateTime;

@Data
public class Violation {
    private Long id;
    private Long userId;
    private String type;
    private String bizType;
    private Long bizId;
    private String target;
    private Integer deduct;
    private String status;
    private Long handlerId;
    private LocalDateTime handleTime;
    private String handleRemark;
    private LocalDateTime createTime;
    private String userName;
    private String userNo;
}
