package com.example.library.dto;

import lombok.Data;

import javax.validation.constraints.NotBlank;

@Data
public class AgentChatDTO {
    private Long conversationId;
    private String sessionId;
    @NotBlank(message = "请输入消息")
    private String message;
}
