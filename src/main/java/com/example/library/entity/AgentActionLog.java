package com.example.library.entity;

import lombok.Data;

import java.time.LocalDateTime;

@Data
public class AgentActionLog {
    private Long id;
    private Long userId;
    private Long conversationId;
    private String traceId;
    private String toolName;
    private String requestJson;
    private String responseJson;
    private Integer success;
    private Integer latencyMs;
    private LocalDateTime createTime;
}
