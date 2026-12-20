package com.example.library.dto;

import lombok.Data;

import javax.validation.constraints.NotBlank;

@Data
public class FineHandleDTO {
    @NotBlank(message = "请选择处理方式")
    private String action;
    private String remark;
}
