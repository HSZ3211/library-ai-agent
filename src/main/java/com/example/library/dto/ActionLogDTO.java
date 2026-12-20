package com.example.library.dto;

import lombok.Data;

@Data
public class ActionLogDTO {
    private Long conversationId;
    private String traceId;
    private String toolName;
    private String requestJson;
    private String responseJson;
    private Boolean success;
    private Integer latencyMs;
}
