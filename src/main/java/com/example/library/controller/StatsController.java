package com.example.library.controller;

import com.example.library.common.Result;
import com.example.library.security.RequireRole;
import com.example.library.service.StatsService;
import com.example.library.service.TaskService;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/admin")
@RequiredArgsConstructor
@RequireRole({"LIBRARIAN", "ADMIN"})
public class StatsController {

    private final StatsService statsService;
    private final TaskService taskService;

    @GetMapping("/stats/overview")
    public Result<Map<String, Object>> overview() {
        return Result.ok(statsService.overview());
    }

    @GetMapping("/stats/borrow-trend")
    public Result<List<Map<String, Object>>> borrowTrend(@RequestParam(defaultValue = "7") int days) {
        return Result.ok(statsService.borrowTrend(days));
    }

    @GetMapping("/stats/occupancy")
    public Result<List<Map<String, Object>>> occupancy(@RequestParam(defaultValue = "7") int days) {
        return Result.ok(statsService.occupancy(days));
    }

    @GetMapping("/stats/heatmap")
    public Result<List<Map<String, Object>>> heatmap(@RequestParam(defaultValue = "7") int days) {
        return Result.ok(statsService.heatmap(days));
    }

    @PostMapping("/tasks/{name}/run")
    @RequireRole({"ADMIN"})
    public Result<Map<String, Object>> runTask(@PathVariable String name) {
        int affected = taskService.runTask(name);
        return Result.ok(java.util.Collections.singletonMap("affected", affected));
    }
}
