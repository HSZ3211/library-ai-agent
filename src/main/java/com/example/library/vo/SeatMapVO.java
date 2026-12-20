package com.example.library.vo;

import lombok.Data;

import java.time.LocalDate;
import java.util.List;

@Data
public class SeatMapVO {
    private Long roomId;
    private String roomName;
    private LocalDate date;
    private Integer startSlot;
    private Integer endSlot;
    private Integer rowCount;
    private Integer colCount;
    private List<SeatCellVO> seats;
}
