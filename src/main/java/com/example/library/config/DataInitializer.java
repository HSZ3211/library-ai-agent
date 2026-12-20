package com.example.library.config;

import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.stereotype.Component;

import java.util.List;
import java.util.Map;

@Slf4j
@Component
@RequiredArgsConstructor
public class DataInitializer implements ApplicationRunner {

    private final JdbcTemplate jdbcTemplate;
    private final BCryptPasswordEncoder passwordEncoder = new BCryptPasswordEncoder();

    @Override
    public void run(ApplicationArguments args) {
        encodeDemoPasswords();
        generateSeatsIfNeeded();
        log.info("Demo data ready: accounts 2023001/lib01/admin initialized (default password: see README)");
    }

    private void encodeDemoPasswords() {
        List<Map<String, Object>> users = jdbcTemplate.queryForList(
                "SELECT id, password FROM sys_user WHERE password NOT LIKE '$2%'");
        for (Map<String, Object> row : users) {
            Long id = ((Number) row.get("id")).longValue();
            jdbcTemplate.update("UPDATE sys_user SET password = ? WHERE id = ?",
                    passwordEncoder.encode(String.valueOf(row.get("password"))), id);
        }
    }

    private void generateSeatsIfNeeded() {
        List<Map<String, Object>> rooms = jdbcTemplate.queryForList(
                "SELECT id, row_count, col_count FROM seat_room ORDER BY id");
        for (Map<String, Object> room : rooms) {
            Long roomId = ((Number) room.get("id")).longValue();
            Integer rows = ((Number) room.get("row_count")).intValue();
            Integer cols = ((Number) room.get("col_count")).intValue();
            Integer existing = jdbcTemplate.queryForObject(
                    "SELECT COUNT(*) FROM seat WHERE room_id = ?", Integer.class, roomId);
            if (existing != null && existing > 0) {
                continue;
            }
            for (int r = 1; r <= rows; r++) {
                for (int c = 1; c <= cols; c++) {
                    String seatNo = String.valueOf((char) ('A' + r - 1)) + String.format("%02d", c);
                    jdbcTemplate.update(
                            "INSERT INTO seat (room_id, seat_no, row_no, col_no, status) VALUES (?, ?, ?, ?, 1)",
                            roomId, seatNo, r, c);
                }
            }
        }
    }
}
