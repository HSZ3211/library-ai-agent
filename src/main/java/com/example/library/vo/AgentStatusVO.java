package com.example.library.vo;

import lombok.Data;

import java.math.BigDecimal;

@Data
public class AgentStatusVO {
    private Long userId;
    private String realName;
    private String userNo;
    private Integer creditScore;
    private Integer borrowLimit;
    private Integer activeBorrows;
    private Integer overdueCount;
    private BigDecimal unpaidFine;
    private Boolean canBorrow;
    private Boolean canReserve;
    private String statusText;
}
