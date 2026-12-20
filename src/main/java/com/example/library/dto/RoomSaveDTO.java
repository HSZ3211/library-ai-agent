package com.example.library.dto;

import lombok.Data;

import javax.validation.constraints.NotBlank;
import javax.validation.constraints.NotNull;
import java.time.LocalTime;

@Data
public class RoomSaveDTO {
    @NotBlank(message = "房间名称不能为空")
    private String name;
    private String shortName;
    @NotBlank(message = "楼栋不能为空")
    private String building;
    @NotNull(message = "楼层不能为空")
    private Integer floor;
    @NotNull(message = "开放开始时间不能为空")
    private LocalTime openStart;
    @NotNull(message = "开放结束时间不能为空")
    private LocalTime openEnd;
    @NotNull(message = "行数不能为空")
    private Integer rowCount;
    @NotNull(message = "列数不能为空")
    private Integer colCount;
    private Integer status;
}
