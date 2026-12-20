package com.example.library.service;

import com.example.library.common.BizException;
import com.example.library.common.ErrorCode;
import com.example.library.dto.RoomSaveDTO;
import com.example.library.entity.Seat;
import com.example.library.entity.SeatReservationSlot;
import com.example.library.entity.SeatRoom;
import com.example.library.entity.TimeSlot;
import com.example.library.mapper.SeatMapper;
import com.example.library.mapper.SeatReservationSlotMapper;
import com.example.library.mapper.SeatRoomMapper;
import com.example.library.mapper.TimeSlotMapper;
import com.example.library.util.CodeGenerator;
import com.example.library.vo.RoomVO;
import com.example.library.vo.SeatCellVO;
import com.example.library.vo.SeatMapVO;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDate;
import java.time.LocalTime;
import java.util.*;
import java.util.stream.Collectors;

@Service
@RequiredArgsConstructor
public class RoomService {

    private final SeatRoomMapper roomMapper;
    private final SeatMapper seatMapper;
    private final SeatReservationSlotMapper slotMapper;
    private final TimeSlotMapper timeSlotMapper;
    private final CodeGenerator codeGenerator;

    public List<RoomVO> listActive() {
        List<TimeSlot> slots = timeSlotMapper.findAll();
        List<RoomVO> rooms = roomMapper.listActive();
        LocalDate today = codeGenerator.today();
        int currentSlot = currentSlot(slots);
        for (RoomVO room : rooms) {
            applySlotRange(room, slots);
            int total = room.getTotalSeats() == null ? 0 : room.getTotalSeats();
            if (currentSlot > 0) {
                int occupied = distinctOccupied(room.getId(), today, currentSlot, currentSlot);
                room.setAvailableSeats(Math.max(0, total - occupied));
            } else {
                room.setAvailableSeats(total);
            }
        }
        return rooms;
    }

    public List<RoomVO> listAllAdmin() {
        List<TimeSlot> slots = timeSlotMapper.findAll();
        List<RoomVO> rooms = roomMapper.listAll();
        for (RoomVO room : rooms) {
            applySlotRange(room, slots);
        }
        return rooms;
    }

    public SeatRoom requireRoom(Long id) {
        SeatRoom room = roomMapper.findById(id);
        if (room == null) {
            throw new BizException(ErrorCode.NOT_FOUND, "自习室不存在");
        }
        return room;
    }

    public SeatMapVO seatMap(Long roomId, LocalDate date, int startSlot, int endSlot) {
        SeatRoom room = requireRoom(roomId);
        if (room.getStatus() == null || room.getStatus() != 1) {
            throw new BizException(ErrorCode.STATE_INVALID, "自习室未开放");
        }
        LocalDate today = codeGenerator.today();
        if (date == null) date = today;
        if (date.isBefore(today) || date.isAfter(today.plusDays(6))) {
            throw new BizException(ErrorCode.BAD_REQUEST, "只能查看今天起 7 天内的座位");
        }
        int[] allowed = allowedSlots(room);
        if (startSlot < allowed[0] || endSlot > allowed[1] || startSlot > endSlot) {
            throw new BizException(ErrorCode.BAD_REQUEST, "所选时段不在房间开放时间内");
        }

        List<Seat> seats = seatMapper.listActiveByRoom(roomId);
        List<SeatReservationSlot> occupied = slotMapper.listOccupied(roomId, date, startSlot, endSlot);
        Map<Long, List<Integer>> occupiedBySeat = occupied.stream().collect(Collectors.groupingBy(
                SeatReservationSlot::getSeatId, Collectors.mapping(SeatReservationSlot::getSlotIndex, Collectors.toList())));

        List<SeatCellVO> cells = seats.stream().map(seat -> {
            SeatCellVO cell = new SeatCellVO();
            cell.setId(seat.getId());
            cell.setSeatNo(seat.getSeatNo());
            cell.setRowNo(seat.getRowNo());
            cell.setColNo(seat.getColNo());
            cell.setStatus(seat.getStatus());
            cell.setOccupiedSlots(occupiedBySeat.getOrDefault(seat.getId(), Collections.emptyList()));
            return cell;
        }).collect(Collectors.toList());

        SeatMapVO vo = new SeatMapVO();
        vo.setRoomId(roomId);
        vo.setRoomName(room.getName());
        vo.setDate(date);
        vo.setStartSlot(startSlot);
        vo.setEndSlot(endSlot);
        vo.setRowCount(room.getRowCount());
        vo.setColCount(room.getColCount());
        vo.setSeats(cells);
        return vo;
    }

    public int[] allowedSlots(SeatRoom room) {
        List<TimeSlot> slots = timeSlotMapper.findAll();
        int first = -1, last = -1;
        for (TimeSlot s : slots) {
            if (!s.getStartTime().isBefore(room.getOpenStart()) && !s.getEndTime().isAfter(room.getOpenEnd())) {
                if (first < 0) first = s.getSlotIndex();
                last = s.getSlotIndex();
            }
        }
        if (first < 0) {
            throw new BizException(ErrorCode.STATE_INVALID, "房间开放时间配置无效");
        }
        return new int[]{first, last};
    }

    public List<TimeSlot> timeSlots() {
        return timeSlotMapper.findAll();
    }

    public TimeSlot slot(int index) {
        for (TimeSlot s : timeSlotMapper.findAll()) {
            if (s.getSlotIndex() == index) return s;
        }
        throw new BizException(ErrorCode.BAD_REQUEST, "时段不合法");
    }

    @Transactional
    public SeatRoom create(RoomSaveDTO dto) {
        validateRoomTime(dto);
        SeatRoom room = new SeatRoom();
        copy(room, dto);
        room.setStatus(dto.getStatus() == null ? 1 : dto.getStatus());
        roomMapper.insert(room);
        generateSeats(room.getId());
        return room;
    }

    @Transactional
    public void update(Long id, RoomSaveDTO dto) {
        validateRoomTime(dto);
        SeatRoom room = requireRoom(id);
        copy(room, dto);
        roomMapper.update(room);
        generateSeats(id);
    }

    public void updateStatus(Long id, int status) {
        roomMapper.updateStatus(id, status);
    }

    @Transactional
    public int generateSeats(Long roomId) {
        SeatRoom room = requireRoom(roomId);
        List<Seat> existing = seatMapper.listByRoom(roomId);
        Set<String> existingNos = existing.stream().map(Seat::getSeatNo).collect(Collectors.toSet());
        int created = 0;
        for (int r = 1; r <= room.getRowCount(); r++) {
            for (int c = 1; c <= room.getColCount(); c++) {
                String seatNo = String.valueOf((char) ('A' + r - 1)) + String.format("%02d", c);
                if (existingNos.contains(seatNo)) continue;
                Seat seat = new Seat();
                seat.setRoomId(roomId);
                seat.setSeatNo(seatNo);
                seat.setRowNo(r);
                seat.setColNo(c);
                seat.setStatus(1);
                seatMapper.insert(seat);
                created++;
            }
        }
        return created;
    }

    public void updateSeatStatus(Long seatId, int status) {
        if (status != 0 && status != 1) {
            throw new BizException(ErrorCode.BAD_REQUEST, "座位状态不合法");
        }
        seatMapper.updateStatus(seatId, status);
    }

    public int distinctOccupied(Long roomId, LocalDate date, int startSlot, int endSlot) {
        return (int) slotMapper.listOccupied(roomId, date, startSlot, endSlot).stream()
                .map(SeatReservationSlot::getSeatId).distinct().count();
    }

    private int currentSlot(List<TimeSlot> slots) {
        LocalTime now = LocalTime.now(java.time.ZoneId.of("Asia/Shanghai"));
        for (TimeSlot s : slots) {
            if (!now.isBefore(s.getStartTime()) && now.isBefore(s.getEndTime())) {
                return s.getSlotIndex();
            }
        }
        return 0;
    }

    private void applySlotRange(RoomVO room, List<TimeSlot> slots) {
        int first = -1, last = -1;
        for (TimeSlot s : slots) {
            if (!s.getStartTime().isBefore(room.getOpenStart()) && !s.getEndTime().isAfter(room.getOpenEnd())) {
                if (first < 0) first = s.getSlotIndex();
                last = s.getSlotIndex();
            }
        }
        room.setOpenSlotStart(first < 0 ? 1 : first);
        room.setOpenSlotEnd(last < 0 ? 14 : last);
    }

    private void validateRoomTime(RoomSaveDTO dto) {
        if (!dto.getOpenStart().isBefore(dto.getOpenEnd())) {
            throw new BizException(ErrorCode.BAD_REQUEST, "开放开始时间必须早于结束时间");
        }
        if (dto.getRowCount() <= 0 || dto.getColCount() <= 0 || dto.getRowCount() > 20 || dto.getColCount() > 20) {
            throw new BizException(ErrorCode.BAD_REQUEST, "座位行列数需在 1-20 之间");
        }
    }

    private void copy(SeatRoom room, RoomSaveDTO dto) {
        room.setName(dto.getName().trim());
        room.setShortName(dto.getShortName());
        room.setBuilding(dto.getBuilding().trim());
        room.setFloor(dto.getFloor());
        room.setOpenStart(dto.getOpenStart());
        room.setOpenEnd(dto.getOpenEnd());
        room.setRowCount(dto.getRowCount());
        room.setColCount(dto.getColCount());
        if (dto.getStatus() != null) room.setStatus(dto.getStatus());
    }
}
