package com.example.library.controller;

import com.example.library.common.Result;
import com.example.library.entity.Notice;
import com.example.library.mapper.NoticeMapper;
import com.example.library.security.RequireRole;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@RestController
@RequestMapping("/api/admin/notices")
@RequiredArgsConstructor
@RequireRole({"LIBRARIAN", "ADMIN"})
public class AdminNoticeController {

    private final NoticeMapper noticeMapper;

    @GetMapping
    public Result<List<Notice>> list() {
        return Result.ok(noticeMapper.listAll());
    }
}
