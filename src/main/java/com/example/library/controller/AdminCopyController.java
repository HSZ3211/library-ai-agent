package com.example.library.controller;

import com.example.library.common.Result;
import com.example.library.dto.StatusDTO;
import com.example.library.security.RequireRole;
import com.example.library.service.BookService;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import javax.validation.Valid;

@RestController
@RequestMapping("/api/admin/copies")
@RequiredArgsConstructor
@RequireRole({"LIBRARIAN", "ADMIN"})
public class AdminCopyController {

    private final BookService bookService;

    @PutMapping("/{id}/status")
    public Result<Void> status(@PathVariable Long id, @Valid @RequestBody StatusDTO dto) {
        bookService.updateCopyStatus(id, dto.getStatus());
        return Result.ok();
    }
}
