package com.example.library.controller;

import com.example.library.common.PageResult;
import com.example.library.common.Result;
import com.example.library.common.UserContext;
import com.example.library.dto.CreditAdjustDTO;
import com.example.library.dto.StatusDTO;
import com.example.library.entity.SysUser;
import com.example.library.mapper.UserMapper;
import com.example.library.security.RequireRole;
import com.example.library.service.AuthService;
import com.example.library.service.CreditService;
import com.example.library.vo.UserVO;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import javax.validation.Valid;
import java.util.List;
import java.util.stream.Collectors;

@RestController
@RequestMapping("/api/admin/users")
@RequiredArgsConstructor
@RequireRole({"ADMIN"})
public class AdminUserController {

    private final UserMapper userMapper;
    private final AuthService authService;
    private final CreditService creditService;

    @GetMapping
    public Result<PageResult<UserVO>> list(@RequestParam(required = false) String keyword,
                                           @RequestParam(required = false) String role,
                                           @RequestParam(defaultValue = "1") int page,
                                           @RequestParam(defaultValue = "10") int size) {
        page = Math.max(1, page);
        size = Math.min(Math.max(1, size), 100);
        int offset = (page - 1) * size;
        List<SysUser> users = userMapper.search(keyword, role, offset, size);
        List<UserVO> list = users.stream().map(authService::toVO).collect(Collectors.toList());
        long total = userMapper.countSearch(keyword, role);
        return Result.ok(new PageResult<>(list, total, page, size));
    }

    @PutMapping("/{id}/status")
    public Result<Void> status(@PathVariable Long id, @Valid @RequestBody StatusDTO dto) {
        userMapper.updateStatus(id, dto.getStatus());
        return Result.ok();
    }

    @PutMapping("/{id}/password/reset")
    public Result<Void> resetPassword(@PathVariable Long id) {
        authService.resetPassword(id);
        return Result.ok();
    }

    @PutMapping("/{id}/credit")
    public Result<Void> adjustCredit(@PathVariable Long id, @Valid @RequestBody CreditAdjustDTO dto) {
        creditService.manualAdjust(id, dto.getDelta(), dto.getReason(), UserContext.getUserId());
        return Result.ok();
    }
}
