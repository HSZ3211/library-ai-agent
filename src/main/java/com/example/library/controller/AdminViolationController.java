package com.example.library.controller;

import com.example.library.common.BizException;
import com.example.library.common.PageResult;
import com.example.library.common.Result;
import com.example.library.common.UserContext;
import com.example.library.dto.ViolationHandleDTO;
import com.example.library.entity.Violation;
import com.example.library.mapper.ViolationMapper;
import com.example.library.security.RequireRole;
import com.example.library.service.MessageService;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import java.util.List;

@RestController
@RequestMapping("/api/admin/violations")
@RequiredArgsConstructor
@RequireRole({"LIBRARIAN", "ADMIN"})
public class AdminViolationController {

    private final ViolationMapper violationMapper;
    private final MessageService messageService;

    @GetMapping
    public Result<PageResult<Violation>> list(@RequestParam(required = false) String status,
                                              @RequestParam(required = false) String keyword,
                                              @RequestParam(defaultValue = "1") int page,
                                              @RequestParam(defaultValue = "10") int size) {
        page = Math.max(1, page);
        size = Math.min(Math.max(1, size), 100);
        int offset = (page - 1) * size;
        List<Violation> list = violationMapper.list(status, keyword, offset, size);
        long total = violationMapper.count(status, keyword);
        return Result.ok(new PageResult<>(list, total, page, size));
    }

    @PutMapping("/{id}/handle")
    public Result<Void> handle(@PathVariable Long id, @RequestBody(required = false) ViolationHandleDTO dto) {
        Violation violation = violationMapper.findById(id);
        if (violation == null) {
            throw new BizException(40400, "违约记录不存在");
        }
        String remark = dto == null ? null : dto.getRemark();
        violationMapper.handle(id, "RESOLVED", UserContext.getUserId(), remark);
        messageService.send(violation.getUserId(), "SYSTEM", "违约记录已处理",
                "你的违约记录（" + violation.getType() + "）已由馆员处理。" + (remark == null ? "" : "备注：" + remark),
                "VIOLATION", id);
        return Result.ok();
    }
}
