package com.example.library.controller;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.web.servlet.MockMvc;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * 复现手册 01 §4.2：取消预约只接受 PUT，这里故意用 POST 调用，
 * 期望 HTTP 405（方法不支持），而不是 500（服务器内部错误）。
 */
@SpringBootTest
@AutoConfigureMockMvc
class MethodNotAllowedTest {

    @Autowired
    private MockMvc mockMvc;

    @Test
    void wrongHttpMethodReturns405() throws Exception {
        mockMvc.perform(post("/api/reservations/8/cancel"))
                .andExpect(status().isMethodNotAllowed())
                .andExpect(jsonPath("$.code").value(40500));
    }
}