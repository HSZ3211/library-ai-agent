package com.example.library.controller;

import com.example.library.common.PageResult;
import com.example.library.common.Result;
import com.example.library.entity.AgentActionLog;
import com.example.library.mapper.AgentActionLogMapper;
import com.example.library.security.RequireRole;
import com.example.library.service.AgentService;
import com.example.library.service.StatsService;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/admin/agent")
@RequiredArgsConstructor
@RequireRole({"LIBRARIAN", "ADMIN"})
public class AdminAgentController {

    private final StatsService statsService;
    private final AgentService agentService;
    private final AgentActionLogMapper actionLogMapper;

    @GetMapping("/metrics")
    public Result<Map<String, Object>> metrics() {
        return Result.ok(statsService.aiMetrics());
    }

    @GetMapping("/action-logs")
    public Result<PageResult<AgentActionLog>> actionLogs(@RequestParam(required = false) String toolName,
                                                         @RequestParam(defaultValue = "1") int page,
                                                         @RequestParam(defaultValue = "20") int size) {
        List<AgentActionLog> list = agentService.actionLogs(toolName, page, size);
        long total = actionLogMapper.count(toolName);
        return Result.ok(new PageResult<>(list, total, page, size));
    }

    @GetMapping("/knowledge/docs")
    public Result<Map<String, Object>> docs() {
        return Result.ok(agentService.knowledgeDocs());
    }

    @PostMapping("/knowledge/rebuild")
    public Result<Map<String, Object>> rebuild() {
        return Result.ok(agentService.rebuildKnowledge());
    }
}
