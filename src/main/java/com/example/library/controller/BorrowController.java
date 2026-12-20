package com.example.library.controller;

import com.example.library.common.PageResult;
import com.example.library.common.Result;
import com.example.library.common.UserContext;
import com.example.library.dto.BorrowDTO;
import com.example.library.security.RequireRole;
import com.example.library.service.BorrowService;
import com.example.library.vo.BorrowVO;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import javax.validation.Valid;

@RestController
@RequestMapping("/api/borrows")
@RequiredArgsConstructor
public class BorrowController {

    private final BorrowService borrowService;

    @PostMapping
    @RequireRole({"STUDENT"})
    public Result<BorrowVO> borrow(@Valid @RequestBody BorrowDTO dto) {
        return Result.ok(borrowService.borrow(UserContext.getUserId(), dto.getBookId(), null, "SELF", null));
    }

    @GetMapping("/my")
    @RequireRole({"STUDENT"})
    public Result<PageResult<BorrowVO>> my(@RequestParam(required = false) String status) {
        return Result.ok(borrowService.myBorrows(UserContext.getUserId(), status));
    }

    @PutMapping("/{id}/renew")
    @RequireRole({"STUDENT"})
    public Result<BorrowVO> renew(@PathVariable Long id) {
        return Result.ok(borrowService.renew(id, UserContext.getUserId(), false));
    }

    @PutMapping("/{id}/return")
    @RequireRole({"STUDENT"})
    public Result<BorrowVO> returnBook(@PathVariable Long id) {
        return Result.ok(borrowService.returnBook(id, UserContext.getUserId(), false, null));
    }
}
