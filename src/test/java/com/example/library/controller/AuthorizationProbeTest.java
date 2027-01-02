package com.example.library.controller;

import com.example.library.config.TimeConfig;
import com.example.library.dto.ReservationCreateDTO;
import com.example.library.service.ReservationService;   // 用来造一条学生 1 的预约（测试数据）
import com.example.library.vo.ReservationVO;
import com.fasterxml.jackson.databind.JsonNode;          // Jackson 的 JSON 树
import com.fasterxml.jackson.databind.ObjectMapper;      // JSON 解析工具
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc; // 自动配置 MockMvc
import org.springframework.boot.test.context.SpringBootTest;                     // 启动 Spring 容器
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.web.servlet.MockMvc;    // 模拟 HTTP 请求的工具
import org.springframework.test.web.servlet.MvcResult;  // 请求结果
import org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder; // 请求构造器

import java.nio.charset.StandardCharsets;                // 字符集
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;

/**
 * W2-3 越权探测自动化：把手册 01 §0.1 的手工实测固化成 MockMvc 自动测试。
 * 覆盖：未登录 401、角色越权 403、看/改他人数据 404、内部接口令牌 401、错误方法 405。
 */
@SpringBootTest
@AutoConfigureMockMvc
class AuthorizationProbeTest {

    private static final long STUDENT1 = 1L;   // 2023001 张小明（信用 100）
    private static final long STUDENT2 = 2L;   // 2023002 李小雨（信用 55）
    private static final String PASSWORD = "123456"; // 演示账号统一密码

    @Autowired private MockMvc mockMvc;
    @Autowired private ObjectMapper objectMapper;
    @Autowired private ReservationService reservationService;
    @Autowired private JdbcTemplate jdbc;

    @Test
    void allAuthorizationProbesPass() throws Exception {
        // 准备数据：学生 1 的一个 PENDING（待签到）预约，+4 天 9-10 时段
        Long roomId = 1L;
        Long seatId = jdbc.queryForObject(
                "SELECT id FROM seat WHERE room_id = ? AND seat_no = 'A01'", Long.class, roomId);
        LocalDate date = LocalDate.now(TimeConfig.ZONE).plusDays(4);
        cleanup(date, seatId);
        try {
            ReservationCreateDTO dto = new ReservationCreateDTO();
            dto.setRoomId(roomId);
            dto.setSeatId(seatId);
            dto.setDate(date);
            dto.setStartSlot(9);
            dto.setEndSlot(10);
            ReservationVO vo = reservationService.create(STUDENT1, dto); // 直接调 Service 造数据
            Long resId = vo.getId();

            // 三个角色的 token：用登录接口拿
            String tStudent1 = login("2023001");
            String tStudent2 = login("2023002");
            String tAdmin = login("admin");

            List<String> detail = new ArrayList<>();
            // ① 无 token 访问需要登录的接口 → 401（未登录）
            probe("①无token GET /api/reservations/my", get("/api/reservations/my"), 401, 40100, detail);
            // ② 学生 token 访问管理员接口 → 403（角色不够）
            probe("②学生 GET /api/admin/users", get("/api/admin/users")
                    .header("Authorization", "Bearer " + tStudent1), 403, 40300, detail);
            // ③ 不带内部令牌访问内部接口 → 401
            probe("③无内部令牌 GET /internal/agent/rooms", get("/internal/agent/rooms"), 401, 40100, detail);
            // ④ 错误的内部令牌 → 401
            probe("④错内部令牌 GET /internal/agent/rooms", get("/internal/agent/rooms")
                    .header("X-Internal-Token", "wrong-token"), 401, 40100, detail);
            // ⑤ 学生 2 取消学生 1 的预约 → 404（SQL 同时限定 id + user_id，查不到）
            probe("⑤学生2取消学生1的预约", put("/api/reservations/" + resId + "/cancel")
                    .header("Authorization", "Bearer " + tStudent2), 404, 40400, detail);
            // ⑥ 学生调管理端取消接口 → 403（角色隔离）
            probe("⑥学生调管理端取消", put("/api/admin/reservations/" + resId + "/cancel")
                    .header("Authorization", "Bearer " + tStudent1), 403, 40300, detail);
            // ⑦ 管理员调 AI 对话接口 → 403（小渡仅对学生开放）
            probe("⑦管理员 POST /api/agent/chat", post("/api/agent/chat")
                    .header("Authorization", "Bearer " + tAdmin)
                    .contentType(MediaType.APPLICATION_JSON).content("{\"message\":\"hi\"}"), 403, 40300, detail);
            // ⑧ 用 POST 调只接受 PUT 的取消接口 → 405（不是 500）
            probe("⑧POST 调取消接口", post("/api/reservations/" + resId + "/cancel"), 405, 40500, detail);
            // ⑨ 属主取消自己的预约 → 200 成功
            probe("⑨属主取消自己的预约", put("/api/reservations/" + resId + "/cancel")
                    .header("Authorization", "Bearer " + tStudent1), 200, 0, detail);
            // ⑩ 同一预约再取消一次 → 409（状态机：已取消不能再取消）
            probe("⑩重复取消同一预约", put("/api/reservations/" + resId + "/cancel")
                    .header("Authorization", "Bearer " + tStudent1), 409, 40906, detail);

            System.out.println("[W2-3] probes=" + detail.size() + " passed=" + detail.size());
            for (String line : detail) {
                System.out.println("[W2-3] " + line);
            }
        } finally {
            cleanup(date, seatId);
        }
    }

    /** 用账号密码调登录接口，返回 token */
    private String login(String userNo) throws Exception {
        MvcResult r = mockMvc.perform(post("/api/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"userNo\":\"" + userNo + "\",\"password\":\"" + PASSWORD + "\"}"))
                .andReturn();
        assertEquals(200, r.getResponse().getStatus(), "登录失败: " + userNo);
        JsonNode root = objectMapper.readTree(r.getResponse().getContentAsString(StandardCharsets.UTF_8));
        return root.path("data").path("token").asText();  // data.token
    }

    /** 发一个探测请求，断言 HTTP 状态码 + 业务 code，并记录结果行 */
    private void probe(String name, MockHttpServletRequestBuilder req, int expectHttp, int expectCode,
                       List<String> detail) throws Exception {
        MvcResult result = mockMvc.perform(req).andReturn();
        int http = result.getResponse().getStatus();
        String body = result.getResponse().getContentAsString(StandardCharsets.UTF_8);
        int code = -1;
        try {
            code = objectMapper.readTree(body).path("code").asInt(-1); // 解析 JSON 里的 code 字段
        } catch (Exception ignored) {
            // 非 JSON 响应，保持 code=-1
        }
        detail.add(name + " -> http=" + http + ", code=" + code);
        assertEquals(expectHttp, http, name + " 期望 HTTP " + expectHttp + "，实际 body=" + body);
        assertEquals(expectCode, code, name + " 期望 code=" + expectCode + "，实际 body=" + body);
    }

    /** 清理测试数据（先删消息，再删时段、预约） */
    private void cleanup(LocalDate date, Long seatId) {
        jdbc.update("DELETE FROM message WHERE user_id = ? AND type = 'SEAT' AND biz_id IN "
                + "(SELECT id FROM seat_reservation WHERE user_id = ? AND reserve_date = ?)", STUDENT1, STUDENT1, date);
        jdbc.update("DELETE FROM seat_reservation_slot WHERE seat_id = ? AND reserve_date = ?", seatId, date);
        jdbc.update("DELETE FROM seat_reservation WHERE user_id = ? AND reserve_date = ?", STUDENT1, date);
    }
}