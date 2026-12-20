package com.example.library.service;

import com.example.library.mapper.*;
import com.example.library.util.CodeGenerator;
import com.example.library.vo.RoomVO;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.time.LocalDate;
import java.util.*;

@Service
@RequiredArgsConstructor
public class StatsService {

    private final BorrowRecordMapper borrowMapper;
    private final SeatReservationMapper reservationMapper;
    private final SeatReservationSlotMapper slotMapper;
    private final SeatRoomMapper roomMapper;
    private final UserMapper userMapper;
    private final BookMapper bookMapper;
    private final AgentActionLogMapper actionLogMapper;
    private final CodeGenerator codeGenerator;

    public Map<String, Object> overview() {
        LocalDate today = codeGenerator.today();
        int totalSeats = totalSeats();
        int occupiedToday = slotMapper.countByDate(today);
        Map<String, Object> map = new LinkedHashMap<>();
        map.put("todayBorrowed", borrowMapper.countTodayBorrowed());
        map.put("activeBorrows", borrowMapper.countActiveAll());
        map.put("overdueBorrows", borrowMapper.countOverdueAll());
        map.put("todayReservations", reservationMapper.countToday(today));
        map.put("activeReservations", reservationMapper.countActiveNow());
        map.put("totalSeats", totalSeats);
        map.put("occupancyRate", rate(occupiedToday, totalSeats * 14));
        map.put("activeUsers", userMapper.countActive());
        map.put("bookCount", bookMapper.countActive());
        map.put("roomCount", roomMapper.countActive());
        Long toolTotal = actionLogMapper.countAll();
        Long toolSuccess = actionLogMapper.countSuccess();
        map.put("toolCalls", toolTotal);
        map.put("toolSuccessRate", toolTotal == null || toolTotal == 0 ? 0
                : Math.round((toolSuccess == null ? 0 : toolSuccess) * 1000.0 / toolTotal) / 10.0);
        return map;
    }

    public List<Map<String, Object>> borrowTrend(int days) {
        LocalDate today = codeGenerator.today();
        LocalDate start = today.minusDays(days - 1L);
        Map<String, Long> counts = new HashMap<>();
        for (Map<String, Object> row : borrowMapper.borrowTrend(start)) {
            Object day = row.get("borrow_date");
            Object cnt = row.get("cnt");
            if (day != null) {
                counts.put(day.toString(), ((Number) cnt).longValue());
            }
        }
        List<Map<String, Object>> result = new ArrayList<>();
        for (int i = 0; i < days; i++) {
            LocalDate d = start.plusDays(i);
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("date", d.toString());
            item.put("count", counts.getOrDefault(d.toString(), 0L));
            result.add(item);
        }
        return result;
    }

    public List<Map<String, Object>> occupancy(int days) {
        LocalDate today = codeGenerator.today();
        int totalSeats = totalSeats();
        List<Map<String, Object>> result = new ArrayList<>();
        for (int i = days - 1; i >= 0; i--) {
            LocalDate d = today.minusDays(i);
            int occupied = slotMapper.countByDate(d);
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("date", d.toString());
            item.put("occupiedSlots", occupied);
            item.put("rate", rate(occupied, totalSeats * 14));
            result.add(item);
        }
        return result;
    }

    public List<Map<String, Object>> heatmap(int days) {
        LocalDate today = codeGenerator.today();
        LocalDate start = today.minusDays(days - 1L);
        int totalSeats = totalSeats();
        Map<String, Integer> counts = new HashMap<>();
        for (Map<String, Object> row : slotMapper.heatmap(start, today)) {
            Object date = row.get("reserve_date");
            Object slot = row.get("slot_index");
            Object cnt = row.get("cnt");
            if (date != null && slot != null) {
                counts.put(date.toString() + "#" + slot, ((Number) cnt).intValue());
            }
        }
        List<Map<String, Object>> result = new ArrayList<>();
        for (int weekday = 1; weekday <= 7; weekday++) {
            for (int slot = 1; slot <= 14; slot++) {
                int sum = 0;
                int dayCount = 0;
                for (int i = 0; i < days; i++) {
                    LocalDate d = start.plusDays(i);
                    if (d.getDayOfWeek().getValue() != weekday) continue;
                    dayCount++;
                    sum += counts.getOrDefault(d.toString() + "#" + slot, 0);
                }
                Map<String, Object> item = new LinkedHashMap<>();
                item.put("weekday", weekday);
                item.put("slot", slot);
                item.put("count", sum);
                item.put("rate", dayCount == 0 ? 0 : rate(sum, dayCount * totalSeats));
                result.add(item);
            }
        }
        return result;
    }

    public Map<String, Object> aiMetrics() {
        long total = actionLogMapper.countAll();
        Long success = actionLogMapper.countSuccess();
        Map<String, Object> map = new LinkedHashMap<>();
        map.put("toolCalls", total);
        map.put("toolSuccess", success == null ? 0 : success);
        map.put("toolSuccessRate", total == 0 ? 0 : Math.round((success == null ? 0 : success) * 1000.0 / total) / 10.0);
        return map;
    }

    private int totalSeats() {
        int total = 0;
        for (RoomVO room : roomMapper.listActive()) {
            total += room.getTotalSeats() == null ? 0 : room.getTotalSeats();
        }
        return total;
    }

    private double rate(int numerator, int denominator) {
        if (denominator <= 0) return 0;
        return Math.round(numerator * 1000.0 / denominator) / 10.0;
    }
}
