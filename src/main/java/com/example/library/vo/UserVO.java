package com.example.library.vo;

import lombok.Data;

import java.time.LocalDateTime;

@Data
public class UserVO {
    private Long id;
    private String userNo;
    private String realName;
    private String role;
    private String readerType;
    private Integer creditScore;
    private Integer status;
    private String phone;
    private String email;
    private LocalDateTime lastLoginTime;
    private Integer unreadCount;
    private Integer borrowLimit;
}
