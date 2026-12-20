package com.example.library.controller;

import com.example.library.common.Result;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.util.ReflectionTestUtils;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

@SpringBootTest
class HealthControllerTest {

    @Autowired
    private HealthController healthController;

    @Test
    @SuppressWarnings("unchecked")
    void healthAggregatesJavaAndAiStatus() {
        Object original = ReflectionTestUtils.getField(healthController, "aiBaseUrl");
        try {
            // 指向一个必然不可达的端口，验证降级分支
            ReflectionTestUtils.setField(healthController, "aiBaseUrl", "http://127.0.0.1:1");
            Result<Map<String, Object>> result = healthController.health();
            assertEquals(0, result.getCode());
            Map<String, Object> data = result.getData();
            assertEquals("UP", data.get("status"));
            Map<String, Object> ai = (Map<String, Object>) data.get("ai");
            assertNotNull(ai);
            assertEquals("DOWN", ai.get("status"));
        } finally {
            ReflectionTestUtils.setField(healthController, "aiBaseUrl", original);
        }
    }
}
