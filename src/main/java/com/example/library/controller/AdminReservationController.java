package com.example.library.controller;

import com.example.library.common.PageResult;
import com.example.library.common.Result;
import com.example.library.security.RequireRole;
import com.example.library.service.ReservationService;
import com.example.library.vo.ReservationVO;
import lombok.RequiredArgsConstructor;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.web.bind.annotation.*;

import java.time.LocalDate;

@RestController
@RequestMapping("/api/admin/reservations")
@RequiredArgsConstructor
@RequireRole({"LIBRARIAN", "ADMIN"})
public class AdminReservationController {

    private final ReservationService reservationService;

    @GetMapping
    public Result<PageResult<ReservationVO>> list(
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate date,
            @RequestParam(required = false) Long roomId,
            @RequestParam(required = false) String status,
            @RequestParam(required = false) String keyword,
            @RequestParam(defaultValue = "1") int page,
            @RequestParam(defaultValue = "10") int size) {
        return Result.ok(reservationService.adminList(date, roomId, status, keyword, page, size));
    }

    @PutMapping("/{id}/cancel")
    public Result<Void> cancel(@PathVariable Long id) {
        reservationService.cancel(id, null, true);
        return Result.ok();
    }
}
