package com.example.library.dto;

import lombok.Data;

import javax.validation.constraints.NotBlank;

@Data
public class ProxyBorrowDTO {
    @NotBlank(message = "请输入读者学号")
    private String userNo;
    @NotBlank(message = "请扫描副本条码")
    private String barcode;
}
