package com.example.library.dto;

import lombok.Data;

import javax.validation.constraints.Max;
import javax.validation.constraints.Min;
import javax.validation.constraints.NotBlank;
import javax.validation.constraints.NotNull;

@Data
public class CreditAdjustDTO {
    @NotNull(message = "调整分数不能为空")
    @Min(value = -20, message = "单次最多扣 20 分")
    @Max(value = 20, message = "单次最多加 20 分")
    private Integer delta;
    @NotBlank(message = "请填写调整原因")
    private String reason;
}
