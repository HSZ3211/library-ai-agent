package com.example.library.entity;

import lombok.Data;

import java.time.LocalDateTime;

@Data
public class SysUser {
    private Long id;
    private String userNo;
    private String password;
    private String realName;
    private String role;
    /** 读者类型：UNDERGRAD 本科生 / GRADUATE 研究生 / STAFF 教职工 */
    private String readerType;
    private Integer creditScore;
    private Integer status;
    private String phone;
    private String email;
    private LocalDateTime lastLoginTime;
    private LocalDateTime createTime;
    private LocalDateTime updateTime;
}
