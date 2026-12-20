package com.example.library.dto;

import lombok.Data;

import javax.validation.constraints.NotNull;
import java.time.LocalDate;

@Data
public class ProposalCreateDTO {
    @NotNull(message = "房间不能为空")
    private Long roomId;
    private Long seatId;
    @NotNull(message = "日期不能为空")
    private LocalDate date;
    @NotNull(message = "开始时段不能为空")
    private Integer startSlot;
    @NotNull(message = "结束时段不能为空")
    private Integer endSlot;
    private Long conversationId;
}
