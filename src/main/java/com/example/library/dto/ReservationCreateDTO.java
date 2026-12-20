package com.example.library.dto;

import lombok.Data;

import javax.validation.constraints.Max;
import javax.validation.constraints.Min;
import javax.validation.constraints.NotNull;
import java.time.LocalDate;

@Data
public class ReservationCreateDTO {
    @NotNull(message = "请选择自习室")
    private Long roomId;
    private Long seatId;
    @NotNull(message = "请选择日期")
    private LocalDate date;
    @NotNull(message = "请选择开始时段")
    @Min(value = 1, message = "开始时段不合法")
    @Max(value = 14, message = "开始时段不合法")
    private Integer startSlot;
    @NotNull(message = "请选择结束时段")
    @Min(value = 1, message = "结束时段不合法")
    @Max(value = 14, message = "结束时段不合法")
    private Integer endSlot;
}
