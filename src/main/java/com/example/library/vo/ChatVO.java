package com.example.library.vo;

import lombok.Data;

import java.util.List;

@Data
public class ChatVO {
    private Long conversationId;
    private String sessionId;
    private String reply;
    private List<CitationVO> citations;
    private ProposalVO proposal;
    private List<ToolTraceVO> toolTrace;
    private String traceId;
}
