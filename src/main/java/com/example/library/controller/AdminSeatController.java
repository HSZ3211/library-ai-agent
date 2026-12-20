package com.example.library.controller;

import com.example.library.common.Result;
import com.example.library.dto.StatusDTO;
import com.example.library.security.RequireRole;
import com.example.library.service.RoomService;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import javax.validation.Valid;

@RestController
@RequestMapping("/api/admin/seats")
@RequiredArgsConstructor
@RequireRole({"ADMIN"})
public class AdminSeatController {

    private final RoomService roomService;

    @PutMapping("/{id}/status")
    public Result<Void> status(@PathVariable Long id, @Valid @RequestBody StatusDTO dto) {
        roomService.updateSeatStatus(id, dto.getStatus());
        return Result.ok();
    }
}
