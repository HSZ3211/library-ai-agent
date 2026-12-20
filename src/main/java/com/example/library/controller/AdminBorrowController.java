package com.example.library.controller;

import com.example.library.common.PageResult;
import com.example.library.common.Result;
import com.example.library.common.UserContext;
import com.example.library.dto.FineHandleDTO;
import com.example.library.dto.ProxyBorrowDTO;
import com.example.library.security.RequireRole;
import com.example.library.service.BorrowService;
import com.example.library.vo.BorrowVO;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import javax.validation.Valid;

@RestController
@RequestMapping("/api/admin/borrows")
@RequiredArgsConstructor
@RequireRole({"LIBRARIAN", "ADMIN"})
public class AdminBorrowController {

    private final BorrowService borrowService;

    @GetMapping
    public Result<PageResult<BorrowVO>> list(@RequestParam(required = false) String status,
                                             @RequestParam(required = false) String keyword,
                                             @RequestParam(defaultValue = "1") int page,
                                             @RequestParam(defaultValue = "10") int size) {
        return Result.ok(borrowService.adminList(status, keyword, page, size));
    }

    @PostMapping("/proxy")
    public Result<BorrowVO> proxy(@Valid @RequestBody ProxyBorrowDTO dto) {
        return Result.ok(borrowService.proxyBorrow(dto.getUserNo(), dto.getBarcode(), UserContext.getUserId()));
    }

    @PutMapping("/{id}/return")
    public Result<BorrowVO> returnBook(@PathVariable Long id) {
        return Result.ok(borrowService.returnBook(id, null, true, UserContext.getUserId()));
    }

    @PutMapping("/{id}/renew")
    public Result<BorrowVO> renew(@PathVariable Long id) {
        return Result.ok(borrowService.renew(id, null, true));
    }

    @PutMapping("/{id}/fine")
    public Result<Void> fine(@PathVariable Long id, @Valid @RequestBody FineHandleDTO dto) {
        borrowService.handleFine(id, dto.getAction(), UserContext.getUserId());
        return Result.ok();
    }
}
