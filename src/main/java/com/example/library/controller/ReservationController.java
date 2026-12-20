package com.example.library.controller;

import com.example.library.common.PageResult;
import com.example.library.common.Result;
import com.example.library.common.UserContext;
import com.example.library.dto.CheckinDTO;
import com.example.library.dto.ReservationCreateDTO;
import com.example.library.security.RequireRole;
import com.example.library.service.ReservationService;
import com.example.library.vo.ReservationVO;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import javax.validation.Valid;

@RestController
@RequestMapping("/api/reservations")
@RequiredArgsConstructor
public class ReservationController {

    private final ReservationService reservationService;

    @PostMapping
    @RequireRole({"STUDENT"})
    public Result<ReservationVO> create(@Valid @RequestBody ReservationCreateDTO dto) {
        return Result.ok(reservationService.create(UserContext.getUserId(), dto));
    }

    @GetMapping("/my")
    @RequireRole({"STUDENT"})
    public Result<PageResult<ReservationVO>> my(@RequestParam(required = false) String status) {
        return Result.ok(reservationService.myReservations(UserContext.getUserId(), status));
    }

    @PutMapping("/{id}/cancel")
    @RequireRole({"STUDENT"})
    public Result<Void> cancel(@PathVariable Long id) {
        reservationService.cancel(id, UserContext.getUserId(), false);
        return Result.ok();
    }

    @PostMapping("/{id}/checkin")
    @RequireRole({"STUDENT"})
    public Result<ReservationVO> checkin(@PathVariable Long id, @Valid @RequestBody CheckinDTO dto) {
        return Result.ok(reservationService.checkin(id, UserContext.getUserId(), dto.getCode()));
    }
}
