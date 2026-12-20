package com.example.library.dto;

import lombok.Data;

import javax.validation.constraints.NotBlank;

@Data
public class LoginDTO {
    @NotBlank(message = "请输入账号")
    private String userNo;
    @NotBlank(message = "请输入密码")
    private String password;
}
