package com.example.library.controller;

import com.example.library.common.Result;
import com.example.library.entity.SeatRoom;
import com.example.library.entity.TimeSlot;
import com.example.library.service.RoomService;
import com.example.library.vo.RoomVO;
import com.example.library.vo.SeatMapVO;
import lombok.RequiredArgsConstructor;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.web.bind.annotation.*;

import java.time.LocalDate;
import java.util.List;

@RestController
@RequestMapping("/api")
@RequiredArgsConstructor
public class RoomController {

    private final RoomService roomService;

    @GetMapping("/rooms")
    public Result<List<RoomVO>> rooms() {
        return Result.ok(roomService.listActive());
    }

    @GetMapping("/rooms/{id}")
    public Result<SeatRoom> room(@PathVariable Long id) {
        return Result.ok(roomService.requireRoom(id));
    }

    @GetMapping("/rooms/{id}/seat-map")
    public Result<SeatMapVO> seatMap(@PathVariable Long id,
                                     @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate date,
                                     @RequestParam(required = false) Integer startSlot,
                                     @RequestParam(required = false) Integer endSlot) {
        int[] allowed = roomService.allowedSlots(roomService.requireRoom(id));
        int start = startSlot == null ? allowed[0] : startSlot;
        int end = endSlot == null ? allowed[1] : endSlot;
        return Result.ok(roomService.seatMap(id, date, start, end));
    }

    @GetMapping("/time-slots")
    public Result<List<TimeSlot>> timeSlots() {
        return Result.ok(roomService.timeSlots());
    }
}
