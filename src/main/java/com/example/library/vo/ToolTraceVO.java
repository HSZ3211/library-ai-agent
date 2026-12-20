package com.example.library.vo;

import lombok.Data;

import java.util.Map;

@Data
public class ToolTraceVO {
    private String name;
    private Map<String, Object> arguments;
    private Boolean ok;
    private Integer latencyMs;
    private String message;
}
