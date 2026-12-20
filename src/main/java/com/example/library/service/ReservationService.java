package com.example.library.service;

import com.example.library.common.BizException;
import com.example.library.common.ErrorCode;
import com.example.library.common.PageResult;
import com.example.library.dto.ReservationCreateDTO;
import com.example.library.entity.*;
import com.example.library.mapper.*;
import com.example.library.util.CodeGenerator;
import com.example.library.vo.AlternativesVO;
import com.example.library.vo.ReservationVO;
import lombok.RequiredArgsConstructor;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Clock;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.*;
import java.util.stream.Collectors;

@Service
@RequiredArgsConstructor
public class ReservationService {

    private static final ZoneId ZONE = ZoneId.of("Asia/Shanghai");
    private static final int MAX_SLOTS_PER_BOOKING = 4;
    private static final int MAX_DAILY_COUNT = 2;
    private static final int MAX_DAILY_SLOTS = 6;

    private final UserMapper userMapper;
    private final SeatRoomMapper roomMapper;
    private final SeatMapper seatMapper;
    private final SeatReservationMapper reservationMapper;
    private final SeatReservationSlotMapper slotMapper;
    private final TimeSlotMapper timeSlotMapper;
    private final ViolationMapper violationMapper;
    private final CreditService creditService;
    private final MessageService messageService;
    private final RoomService roomService;
    private final CodeGenerator codeGenerator;
    private final Clock clock;

    @Transactional(rollbackFor = Exception.class)
    public ReservationVO create(Long userId, ReservationCreateDTO dto) {
        Validated validated = validate(userId, dto.getRoomId(), dto.getSeatId(), dto.getDate(),
                dto.getStartSlot(), dto.getEndSlot(), true);
        Seat seat = validated.seat;
        if (seat == null) {
            seat = chooseSeat(dto.getRoomId(), dto.getDate(), dto.getStartSlot(), dto.getEndSlot());
        }
        return insertReservation(userId, validated.room, seat, dto.getDate(), dto.getStartSlot(), dto.getEndSlot());
    }

    /**
     * Full rule validation shared by manual reservation and agent proposal.
     * Locks the user row when serializing daily limits is needed.
     */
    public Validated validate(Long userId, Long roomId, Long seatId, LocalDate date,
                              Integer startSlot, Integer endSlot, boolean lockUser) {
        if (startSlot == null || endSlot == null || startSlot < 1 || endSlot > 14 || startSlot > endSlot) {
            throw new BizException(ErrorCode.BAD_REQUEST, "预约时段不合法");
        }
        if (endSlot - startSlot + 1 > MAX_SLOTS_PER_BOOKING) {
            throw new BizException(ErrorCode.BAD_REQUEST, "单次最多预约连续 4 个时段");
        }
        SysUser user = lockUser ? userMapper.selectForUpdate(userId) : userMapper.findById(userId);
        if (user == null || user.getStatus() == null || user.getStatus() != 1) {
            throw new BizException(ErrorCode.UNAUTHORIZED, "账号不可用");
        }
        if (user.getCreditScore() < 60) {
            throw new BizException(ErrorCode.CREDIT_LOW, "信用分低于 60，暂停预约");
        }
        LocalDate today = codeGenerator.today();
        if (date == null || date.isBefore(today) || date.isAfter(today.plusDays(6))) {
            throw new BizException(ErrorCode.BAD_REQUEST, "只能预约今天起 7 天内的座位");
        }
        SeatRoom room = roomMapper.findById(roomId);
        if (room == null || room.getStatus() == null || room.getStatus() != 1) {
            throw new BizException(ErrorCode.NOT_FOUND, "自习室不存在或未开放");
        }
        int[] allowed = roomService.allowedSlots(room);
        if (startSlot < allowed[0] || endSlot > allowed[1]) {
            throw new BizException(ErrorCode.BAD_REQUEST, "所选时段不在房间开放时间内");
        }
        List<TimeSlot> slots = timeSlotMapper.findAll();
        TimeSlot start = slotOf(slots, startSlot);
        TimeSlot end = slotOf(slots, endSlot);
        LocalDateTime startTime = LocalDateTime.of(date, start.getStartTime());
        LocalDateTime endTime = LocalDateTime.of(date, end.getEndTime());
        // 当天时段必须尚未开始：开始后签到窗口只有 30 分钟，若允许预约已开始的时段，
        // 用户可能约上就无法签到，随后被判定爽约扣分。
        if (date.equals(today) && !startTime.isAfter(LocalDateTime.now(clock))) {
            throw new BizException(ErrorCode.BAD_REQUEST, "所选时段已开始或已过去，请选择更晚的时段");
        }

        if (reservationMapper.countDaily(userId, date) >= MAX_DAILY_COUNT) {
            throw new BizException(ErrorCode.LIMIT_EXCEEDED, "每天最多预约 2 次");
        }
        int usedSlots = reservationMapper.sumDailySlots(userId, date);
        if (usedSlots + (endSlot - startSlot + 1) > MAX_DAILY_SLOTS) {
            throw new BizException(ErrorCode.LIMIT_EXCEEDED, "每天累计最多预约 6 个时段");
        }
        if (reservationMapper.countUserOverlap(userId, date, startSlot, endSlot) > 0) {
            throw new BizException(ErrorCode.SEAT_CONFLICT, "你在该时段已有其他预约");
        }

        Seat seat = null;
        if (seatId != null) {
            seat = seatMapper.findById(seatId);
            if (seat == null || !seat.getRoomId().equals(roomId) || seat.getStatus() == null || seat.getStatus() != 1) {
                throw new BizException(ErrorCode.NOT_FOUND, "座位不存在或不可用");
            }
            if (slotMapper.countSeatSlots(seatId, date, startSlot, endSlot) > 0) {
                throw new BizException(ErrorCode.SEAT_CONFLICT, "该座位在所选时段已被预约",
                        conflictData(roomId, date, startSlot, endSlot, seatId));
            }
        }
        Validated result = new Validated();
        result.user = user;
        result.room = room;
        result.seat = seat;
        result.date = date;
        result.startSlot = startSlot;
        result.endSlot = endSlot;
        result.startTime = startTime;
        result.endTime = endTime;
        return result;
    }

    public Seat chooseSeat(Long roomId, LocalDate date, int startSlot, int endSlot) {
        for (Seat seat : seatMapper.listActiveByRoom(roomId)) {
            if (slotMapper.countSeatSlots(seat.getId(), date, startSlot, endSlot) == 0) {
                return seat;
            }
        }
        throw new BizException(ErrorCode.SEAT_CONFLICT, "该时段已无可用座位");
    }

    public List<AlternativesVO> alternatives(Long roomId, LocalDate date, int startSlot, int endSlot, Long excludeSeatId) {
        List<AlternativesVO> list = new ArrayList<>();
        for (Seat seat : seatMapper.listActiveByRoom(roomId)) {
            if (excludeSeatId != null && seat.getId().equals(excludeSeatId)) continue;
            if (slotMapper.countSeatSlots(seat.getId(), date, startSlot, endSlot) == 0) {
                list.add(new AlternativesVO(seat.getId(), seat.getSeatNo()));
                if (list.size() >= 3) break;
            }
        }
        return list;
    }

    /** 指定座位在指定日期与连续时段是否仍可预约（启用状态且没有任何占用）。 */
    public boolean isSeatAvailable(Long seatId, LocalDate date, int startSlot, int endSlot) {
        if (seatId == null) return false;
        Seat seat = seatMapper.findById(seatId);
        if (seat == null || seat.getStatus() == null || seat.getStatus() != 1) return false;
        return slotMapper.countSeatSlots(seatId, date, startSlot, endSlot) == 0;
    }

    @Transactional(rollbackFor = Exception.class, noRollbackFor = BizException.class)
    public ReservationVO insertReservation(Long userId, SeatRoom room, Seat seat, LocalDate date,
                                           int startSlot, int endSlot) {
        List<TimeSlot> slots = timeSlotMapper.findAll();
        TimeSlot start = slotOf(slots, startSlot);
        TimeSlot end = slotOf(slots, endSlot);

        SeatReservation reservation = new SeatReservation();
        reservation.setReservationNo(codeGenerator.next("R", "RESERVATION"));
        reservation.setUserId(userId);
        reservation.setRoomId(room.getId());
        reservation.setSeatId(seat.getId());
        reservation.setReserveDate(date);
        reservation.setStartSlot(startSlot);
        reservation.setEndSlot(endSlot);
        reservation.setStartTime(LocalDateTime.of(date, start.getStartTime()));
        reservation.setEndTime(LocalDateTime.of(date, end.getEndTime()));
        reservation.setStatus("PENDING");
        reservation.setCheckinCode(codeGenerator.checkinCode());
        reservationMapper.insert(reservation);

        try {
            for (int i = startSlot; i <= endSlot; i++) {
                slotMapper.insert(reservation.getId(), seat.getId(), date, i);
            }
        } catch (DuplicateKeyException e) {
            // Remove the half-written reservation so the caller can record the conflict
            // without relying on a rollback.
            slotMapper.deleteByReservation(reservation.getId());
            reservationMapper.deleteById(reservation.getId());
            throw new BizException(ErrorCode.SEAT_CONFLICT, "该座位在所选时段已被预约",
                    conflictData(room.getId(), date, startSlot, endSlot, seat.getId()));
        }

        messageService.send(userId, "SEAT", "预约成功",
                room.getName() + " " + seat.getSeatNo() + " 座位，" + date + " " + reservation.getStartTime().toLocalTime()
                        + "-" + reservation.getEndTime().toLocalTime() + "，签到码 " + reservation.getCheckinCode()
                        + "，请在开始后 30 分钟内签到。",
                "SEAT", reservation.getId());
        return reservationMapper.findVOById(reservation.getId());
    }

    public PageResult<ReservationVO> myReservations(Long userId, String status) {
        List<ReservationVO> list = reservationMapper.listMy(userId, status);
        return new PageResult<>(list, list.size(), 1, list.size());
    }

    public List<ReservationVO> myReservationsByDate(Long userId, LocalDate date) {
        return reservationMapper.listMy(userId, null).stream()
                .filter(r -> date == null || date.equals(r.getReserveDate()))
                .collect(Collectors.toList());
    }

    public PageResult<ReservationVO> adminList(LocalDate date, Long roomId, String status, String keyword,
                                               int page, int size) {
        page = Math.max(1, page);
        size = Math.min(Math.max(1, size), 100);
        int offset = (page - 1) * size;
        List<ReservationVO> list = reservationMapper.listAdmin(date, roomId, status, trim(keyword), offset, size);
        long total = reservationMapper.countAdmin(date, roomId, status, trim(keyword));
        return new PageResult<>(list, total, page, size);
    }

    @Transactional(rollbackFor = Exception.class)
    public void cancel(Long reservationId, Long userId, boolean admin) {
        SeatReservation reservation = admin ? reservationMapper.findById(reservationId)
                : reservationMapper.findByIdAndUser(reservationId, userId);
        if (reservation == null) {
            throw new BizException(ErrorCode.NOT_FOUND, "预约不存在");
        }
        if (!"PENDING".equals(reservation.getStatus()) && !"CHECKED_IN".equals(reservation.getStatus())) {
            throw new BizException(ErrorCode.STATE_INVALID, "当前状态不可取消");
        }
        if (!admin && !"PENDING".equals(reservation.getStatus())) {
            throw new BizException(ErrorCode.STATE_INVALID, "已签到，请联系馆员处理");
        }
        if (!admin && LocalDateTime.now(clock).isAfter(reservation.getStartTime())) {
            throw new BizException(ErrorCode.STATE_INVALID, "预约已开始，请联系馆员处理");
        }
        int rows = admin ? reservationMapper.adminCancel(reservationId) : reservationMapper.cancel(reservationId);
        if (rows == 0) {
            throw new BizException(ErrorCode.STATE_INVALID, "预约状态已变化，请刷新");
        }
        slotMapper.deleteByReservation(reservationId);
        messageService.send(reservation.getUserId(), "SEAT", "预约已取消",
                "你在 " + reservation.getReserveDate() + " 的座位预约已取消，座位已释放。", "SEAT", reservationId);
    }

    @Transactional(rollbackFor = Exception.class)
    public ReservationVO checkin(Long reservationId, Long userId, String code) {
        SeatReservation reservation = reservationMapper.findByIdAndUser(reservationId, userId);
        if (reservation == null) {
            throw new BizException(ErrorCode.NOT_FOUND, "预约不存在");
        }
        if (!"PENDING".equals(reservation.getStatus())) {
            throw new BizException(ErrorCode.STATE_INVALID, "当前状态不可签到");
        }
        LocalDateTime now = LocalDateTime.now(clock);
        if (now.isBefore(reservation.getStartTime())) {
            throw new BizException(ErrorCode.STATE_INVALID, "签到尚未开始");
        }
        if (now.isAfter(reservation.getStartTime().plusMinutes(30))) {
            throw new BizException(ErrorCode.STATE_INVALID, "签到窗口已过，请联系馆员");
        }
        if (code == null || !code.trim().equals(reservation.getCheckinCode())) {
            throw new BizException(ErrorCode.BAD_REQUEST, "签到码不正确");
        }
        if (reservationMapper.checkin(reservationId) != 1) {
            throw new BizException(ErrorCode.STATE_INVALID, "签到失败，请刷新后重试");
        }
        creditService.changeCredit(userId, 1, "CHECKIN_ON_TIME", reservationId, codeGenerator.today(), "按时签到");
        messageService.send(userId, "SEAT", "签到成功",
                "你已成功签到，座位使用至 " + reservation.getEndTime() + "。", "SEAT", reservationId);
        return reservationMapper.findVOById(reservationId);
    }

    @Transactional(rollbackFor = Exception.class)
    public int processNoShows() {
        LocalDateTime deadline = LocalDateTime.now(clock).minusMinutes(30);
        List<SeatReservation> candidates = reservationMapper.findNoShowCandidates(deadline);
        int handled = 0;
        for (SeatReservation reservation : candidates) {
            if (reservationMapper.markNoShow(reservation.getId()) != 1) continue;
            slotMapper.deleteByReservation(reservation.getId());
            SeatRoom room = roomMapper.findById(reservation.getRoomId());
            Seat seat = seatMapper.findById(reservation.getSeatId());
            String target = (room == null ? "自习室" : room.getName()) + " " + (seat == null ? "" : seat.getSeatNo())
                    + " " + reservation.getReserveDate();
            if (violationMapper.exists("NO_SHOW", reservation.getId()) == 0) {
                Violation violation = new Violation();
                violation.setUserId(reservation.getUserId());
                violation.setType("NO_SHOW");
                violation.setBizType("SEAT");
                violation.setBizId(reservation.getId());
                violation.setTarget(target);
                violation.setDeduct(10);
                violationMapper.insert(violation);
            }
            creditService.changeCredit(reservation.getUserId(), -10, "NO_SHOW", reservation.getId(),
                    codeGenerator.today(), "座位爽约：" + target);
            messageService.send(reservation.getUserId(), "SEAT", "座位爽约",
                    "你预约的 " + target + " 未在开始后 30 分钟内签到，已判定爽约并扣除 10 分信用分。",
                    "SEAT", reservation.getId());
            handled++;
        }
        return handled;
    }

    @Transactional(rollbackFor = Exception.class)
    public int processCompleted() {
        List<SeatReservation> candidates = reservationMapper.findCompleteCandidates(LocalDateTime.now(clock));
        int handled = 0;
        for (SeatReservation reservation : candidates) {
            if (reservationMapper.markCompleted(reservation.getId()) == 1) {
                handled++;
            }
        }
        return handled;
    }

    public ReservationVO requireVO(Long id) {
        ReservationVO vo = reservationMapper.findVOById(id);
        if (vo == null) {
            throw new BizException(ErrorCode.NOT_FOUND, "预约不存在");
        }
        return vo;
    }

    public Map<String, Object> conflictData(Long roomId, LocalDate date, int startSlot, int endSlot, Long seatId) {
        Map<String, Object> data = new HashMap<>();
        data.put("alternatives", alternatives(roomId, date, startSlot, endSlot, seatId));
        return data;
    }

    private TimeSlot slotOf(List<TimeSlot> slots, int index) {
        return slots.stream().filter(s -> s.getSlotIndex() == index).findFirst()
                .orElseThrow(() -> new BizException(ErrorCode.BAD_REQUEST, "时段不合法"));
    }

    private String trim(String s) {
        return s == null ? null : s.trim();
    }

    public static class Validated {
        public SysUser user;
        public SeatRoom room;
        public Seat seat;
        public LocalDate date;
        public int startSlot;
        public int endSlot;
        public LocalDateTime startTime;
        public LocalDateTime endTime;
    }
}
