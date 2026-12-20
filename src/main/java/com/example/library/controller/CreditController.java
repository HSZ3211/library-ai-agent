package com.example.library.controller;

import com.example.library.common.Result;
import com.example.library.common.UserContext;
import com.example.library.entity.CreditLog;
import com.example.library.security.RequireRole;
import com.example.library.service.CreditService;
import com.example.library.vo.CreditInfoVO;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@RestController
@RequestMapping("/api/credit")
@RequiredArgsConstructor
public class CreditController {

    private final CreditService creditService;

    @GetMapping("/my")
    @RequireRole({"STUDENT"})
    public Result<CreditInfoVO> my() {
        return Result.ok(creditService.info(UserContext.getUserId()));
    }

    @GetMapping("/logs/my")
    @RequireRole({"STUDENT"})
    public Result<List<CreditLog>> logs() {
        return Result.ok(creditService.logs(UserContext.getUserId()));
    }
}
