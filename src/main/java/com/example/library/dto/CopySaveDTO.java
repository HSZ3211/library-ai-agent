package com.example.library.dto;

import lombok.Data;

import javax.validation.constraints.NotBlank;

@Data
public class CopySaveDTO {
    @NotBlank(message = "条码不能为空")
    private String barcode;
    private String location;
    private Integer status;
}
