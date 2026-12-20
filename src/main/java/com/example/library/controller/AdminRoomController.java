package com.example.library.controller;

import com.example.library.common.Result;
import com.example.library.dto.RoomSaveDTO;
import com.example.library.dto.StatusDTO;
import com.example.library.entity.SeatRoom;
import com.example.library.security.RequireRole;
import com.example.library.service.RoomService;
import com.example.library.vo.RoomVO;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import javax.validation.Valid;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/admin/rooms")
@RequiredArgsConstructor
@RequireRole({"ADMIN"})
public class AdminRoomController {

    private final RoomService roomService;

    @GetMapping
    public Result<List<RoomVO>> list() {
        return Result.ok(roomService.listAllAdmin());
    }

    @PostMapping
    public Result<SeatRoom> create(@Valid @RequestBody RoomSaveDTO dto) {
        return Result.ok(roomService.create(dto));
    }

    @PutMapping("/{id}")
    public Result<Void> update(@PathVariable Long id, @Valid @RequestBody RoomSaveDTO dto) {
        roomService.update(id, dto);
        return Result.ok();
    }

    @PutMapping("/{id}/status")
    public Result<Void> status(@PathVariable Long id, @Valid @RequestBody StatusDTO dto) {
        roomService.updateStatus(id, dto.getStatus());
        return Result.ok();
    }

    @PostMapping("/{id}/seats/generate")
    public Result<Map<String, Integer>> generate(@PathVariable Long id) {
        int created = roomService.generateSeats(id);
        return Result.ok(java.util.Collections.singletonMap("created", created));
    }
}
