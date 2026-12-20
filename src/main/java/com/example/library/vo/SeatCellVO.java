package com.example.library.vo;

import lombok.Data;

import java.util.List;

@Data
public class SeatCellVO {
    private Long id;
    private String seatNo;
    private Integer rowNo;
    private Integer colNo;
    private Integer status;
    private List<Integer> occupiedSlots;
}
