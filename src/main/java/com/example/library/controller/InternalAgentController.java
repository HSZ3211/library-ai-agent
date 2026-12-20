package com.example.library.controller;

import com.example.library.common.BizException;
import com.example.library.common.PageResult;
import com.example.library.common.Result;
import com.example.library.common.UserContext;
import com.example.library.dto.ActionLogDTO;
import com.example.library.dto.ProposalCreateDTO;
import com.example.library.entity.Book;
import com.example.library.entity.TimeSlot;
import com.example.library.mapper.UserMapper;
import com.example.library.service.*;
import com.example.library.vo.*;
import lombok.RequiredArgsConstructor;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.web.bind.annotation.*;

import javax.validation.Valid;
import java.time.LocalDate;
import java.util.List;

/**
 * Internal API consumed only by the FastAPI agent. Protected by X-Internal-Token
 * and never exposed through Nginx. The user identity comes from X-User-Id only.
 */
@RestController
@RequestMapping("/internal/agent")
@RequiredArgsConstructor
public class InternalAgentController {

    private final AgentService agentService;
    private final ReservationService reservationService;
    private final RoomService roomService;
    private final BookService bookService;
    private final BorrowService borrowService;
    private final CreditService creditService;
    private final UserMapper userMapper;

    @GetMapping("/users/{id}/status")
    public Result<AgentStatusVO> userStatus(@PathVariable Long id) {
        requireSelf(id);
        return Result.ok(agentService.userStatus(id));
    }

    @GetMapping("/rooms")
    public Result<List<RoomVO>> rooms() {
        return Result.ok(roomService.listActive());
    }

    @GetMapping("/rooms/{id}/seat-map")
    public Result<SeatMapVO> seatMap(@PathVariable Long id,
                                     @RequestParam @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate date,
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

    @GetMapping("/reservations/my")
    public Result<List<ReservationVO>> myReservations(
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate date) {
        return Result.ok(reservationService.myReservationsByDate(requireUser(), date));
    }

    @GetMapping("/borrows/my")
    public Result<PageResult<BorrowVO>> myBorrows(@RequestParam(required = false) String status) {
        return Result.ok(borrowService.myBorrows(requireUser(), status));
    }

    @GetMapping("/books")
    public Result<List<Book>> books(@RequestParam(required = false) String keyword,
                                    @RequestParam(required = false) String category) {
        return Result.ok(bookService.search(keyword, category, true, 1, 5).getList());
    }

    @PostMapping("/proposals")
    public Result<ProposalVO> propose(@Valid @RequestBody ProposalCreateDTO dto) {
        return Result.ok(agentService.createProposal(requireUser(), dto));
    }

    @GetMapping("/proposals/{id}")
    public Result<ProposalVO> proposal(@PathVariable String id) {
        return Result.ok(agentService.getProposal(requireUser(), id));
    }

    @PostMapping("/reservations/{id}/cancel")
    public Result<Void> cancelReservation(@PathVariable Long id) {
        reservationService.cancel(id, requireUser(), false);
        return Result.ok();
    }

    @PostMapping("/action-logs")
    public Result<Void> actionLog(@RequestBody ActionLogDTO dto) {
        agentService.logAction(requireUser(), dto);
        return Result.ok();
    }

    private Long requireUser() {
        Long userId = UserContext.getUserId();
        if (userId == null) {
            throw new BizException(40100, "缺少用户上下文");
        }
        return userId;
    }

    private void requireSelf(Long id) {
        if (!requireUser().equals(id)) {
            throw new BizException(40300, "不能访问其他用户数据");
        }
    }
}
