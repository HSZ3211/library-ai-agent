package com.example.library.vo;

import lombok.Data;

import java.math.BigDecimal;

@Data
public class CreditInfoVO {
    private Integer creditScore;
    private Integer borrowLimit;
    private Integer activeBorrows;
    private Integer overdueCount;
    private BigDecimal unpaidFine;
    private String level;
    private Boolean canBorrow;
    private Boolean canReserve;
    private String summary;
}
