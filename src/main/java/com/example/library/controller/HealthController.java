package com.example.library.controller;

import com.example.library.common.Result;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Scanner;

@RestController
@RequestMapping("/api/health")
@RequiredArgsConstructor
public class HealthController {

    private final ObjectMapper objectMapper;

    @Value("${library.ai.base-url}")
    private String aiBaseUrl;

    /**
     * 聚合健康检查：Java 业务服务自身状态 + Java→Python AI 服务连通性。
     * 只暴露状态字段，便于运维/演示判断“后端在但 AI 没起”的情况。
     */
    @GetMapping
    public Result<Map<String, Object>> health() {
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("status", "UP");
        result.put("service", "library-backend");
        result.put("ai", aiHealth());
        return Result.ok(result);
    }

    private Map<String, Object> aiHealth() {
        Map<String, Object> ai = new LinkedHashMap<>();
        HttpURLConnection connection = null;
        try {
            URL url = new URL(aiBaseUrl + "/health");
            connection = (HttpURLConnection) url.openConnection();
            connection.setRequestMethod("GET");
            connection.setConnectTimeout(1000);
            connection.setReadTimeout(1500);
            int code = connection.getResponseCode();
            if (code != 200) {
                ai.put("status", "DOWN");
                ai.put("httpStatus", code);
                return ai;
            }
            String body;
            try (InputStream in = connection.getInputStream();
                 Scanner scanner = new Scanner(in, StandardCharsets.UTF_8.name()).useDelimiter("\\A")) {
                body = scanner.hasNext() ? scanner.next() : "{}";
            }
            Map<?, ?> payload = objectMapper.readValue(body, Map.class);
            Object statusValue = payload.containsKey("status") ? payload.get("status") : "UP";
            ai.put("status", String.valueOf(statusValue));
            if (payload.containsKey("knowledgeChunks")) ai.put("knowledgeChunks", payload.get("knowledgeChunks"));
            if (payload.containsKey("llmEnabled")) ai.put("llmEnabled", payload.get("llmEnabled"));
            if (payload.containsKey("retrievalMode")) ai.put("retrievalMode", payload.get("retrievalMode"));
        } catch (Exception e) {
            ai.put("status", "DOWN");
            ai.put("message", "AI 服务不可用");
        } finally {
            if (connection != null) {
                connection.disconnect();
            }
        }
        return ai;
    }
}
