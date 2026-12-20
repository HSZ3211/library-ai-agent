package com.example.library.entity;

import lombok.Data;

import java.time.LocalDateTime;

@Data
public class AgentMessage {
    private Long id;
    private Long conversationId;
    private String role;
    private String content;
    private String citationsJson;
    private String toolCallsJson;
    private String proposalJson;
    private String traceId;
    private LocalDateTime createTime;
}
