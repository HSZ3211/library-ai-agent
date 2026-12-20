package com.example.library.controller;

import com.example.library.common.PageResult;
import com.example.library.common.Result;
import com.example.library.dto.BookSaveDTO;
import com.example.library.dto.CopySaveDTO;
import com.example.library.dto.StatusDTO;
import com.example.library.entity.Book;
import com.example.library.entity.BookCopy;
import com.example.library.security.RequireRole;
import com.example.library.service.BookService;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import javax.validation.Valid;
import java.util.List;

@RestController
@RequestMapping("/api/admin/books")
@RequiredArgsConstructor
@RequireRole({"LIBRARIAN", "ADMIN"})
public class AdminBookController {

    private final BookService bookService;

    @GetMapping
    public Result<PageResult<Book>> list(@RequestParam(required = false) String keyword,
                                         @RequestParam(required = false) String category,
                                         @RequestParam(required = false) Integer status,
                                         @RequestParam(defaultValue = "1") int page,
                                         @RequestParam(defaultValue = "10") int size) {
        return Result.ok(bookService.adminSearch(keyword, category, status, page, size));
    }

    @PostMapping
    public Result<Book> create(@Valid @RequestBody BookSaveDTO dto) {
        return Result.ok(bookService.save(dto));
    }

    @PutMapping("/{id}")
    public Result<Void> update(@PathVariable Long id, @Valid @RequestBody BookSaveDTO dto) {
        bookService.update(id, dto);
        return Result.ok();
    }

    @PutMapping("/{id}/status")
    public Result<Void> status(@PathVariable Long id, @Valid @RequestBody StatusDTO dto) {
        bookService.updateStatus(id, dto.getStatus());
        return Result.ok();
    }

    @GetMapping("/{id}/copies")
    public Result<List<BookCopy>> copies(@PathVariable Long id) {
        return Result.ok(bookService.copies(id));
    }

    @PostMapping("/{id}/copies")
    public Result<Void> addCopy(@PathVariable Long id, @Valid @RequestBody CopySaveDTO dto) {
        bookService.addCopy(id, dto);
        return Result.ok();
    }
}
