package com.example.library.dto;

import lombok.Data;

import javax.validation.constraints.NotBlank;

@Data
public class CheckinDTO {
    @NotBlank(message = "请输入 6 位签到码")
    private String code;
}
