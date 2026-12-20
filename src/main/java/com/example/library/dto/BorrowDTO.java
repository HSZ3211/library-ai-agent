package com.example.library.dto;

import lombok.Data;

import javax.validation.constraints.NotNull;

@Data
public class BorrowDTO {
    @NotNull(message = "请选择图书")
    private Long bookId;
}
