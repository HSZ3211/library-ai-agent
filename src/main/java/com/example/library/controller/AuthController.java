package com.example.library.controller;

import com.example.library.common.Result;
import com.example.library.common.UserContext;
import com.example.library.dto.LoginDTO;
import com.example.library.dto.PasswordDTO;
import com.example.library.service.AuthService;
import com.example.library.vo.LoginVO;
import com.example.library.vo.UserVO;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import javax.validation.Valid;

@RestController
@RequestMapping("/api/auth")
@RequiredArgsConstructor
public class AuthController {

    private final AuthService authService;

    @PostMapping("/login")
    public Result<LoginVO> login(@Valid @RequestBody LoginDTO dto) {
        return Result.ok(authService.login(dto));
    }

    @PostMapping("/logout")
    public Result<Void> logout() {
        return Result.ok();
    }

    @GetMapping("/me")
    public Result<UserVO> me() {
        return Result.ok(authService.me(UserContext.getUserId()));
    }

    @PutMapping("/password")
    public Result<Void> changePassword(@Valid @RequestBody PasswordDTO dto) {
        authService.changePassword(UserContext.getUserId(), dto);
        return Result.ok();
    }
}
