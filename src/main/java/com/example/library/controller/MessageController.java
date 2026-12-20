package com.example.library.controller;

import com.example.library.common.PageResult;
import com.example.library.common.Result;
import com.example.library.common.UserContext;
import com.example.library.entity.Message;
import com.example.library.security.RequireRole;
import com.example.library.service.MessageService;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import java.util.Map;

@RestController
@RequestMapping("/api/messages")
@RequiredArgsConstructor
@RequireRole({"STUDENT"})
public class MessageController {

    private final MessageService messageService;

    @GetMapping
    public Result<PageResult<Message>> list(@RequestParam(required = false) String type,
                                            @RequestParam(required = false) Integer readFlag,
                                            @RequestParam(defaultValue = "1") int page,
                                            @RequestParam(defaultValue = "20") int size) {
        return Result.ok(messageService.page(UserContext.getUserId(), type, readFlag, page, size));
    }

    @GetMapping("/unread-count")
    public Result<Map<String, Integer>> unreadCount() {
        return Result.ok(java.util.Collections.singletonMap("count", messageService.unreadCount(UserContext.getUserId())));
    }

    @PutMapping("/{id}/read")
    public Result<Void> read(@PathVariable Long id) {
        messageService.markRead(id, UserContext.getUserId());
        return Result.ok();
    }

    @PutMapping("/read-all")
    public Result<Void> readAll() {
        messageService.markAllRead(UserContext.getUserId());
        return Result.ok();
    }
}
