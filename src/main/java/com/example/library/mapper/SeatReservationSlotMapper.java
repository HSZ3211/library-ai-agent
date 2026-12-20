package com.example.library.mapper;

import com.example.library.entity.SeatReservationSlot;
import org.apache.ibatis.annotations.*;

import java.time.LocalDate;
import java.util.List;
import java.util.Map;

@Mapper
public interface SeatReservationSlotMapper {

    @Insert("INSERT INTO seat_reservation_slot (reservation_id, seat_id, reserve_date, slot_index) VALUES (#{reservationId}, #{seatId}, #{date}, #{slotIndex})")
    int insert(@Param("reservationId") Long reservationId, @Param("seatId") Long seatId,
               @Param("date") LocalDate date, @Param("slotIndex") int slotIndex);

    @Delete("DELETE FROM seat_reservation_slot WHERE reservation_id = #{reservationId}")
    int deleteByReservation(@Param("reservationId") Long reservationId);

    @Select("SELECT sl.id, sl.reservation_id, sl.seat_id, sl.reserve_date, sl.slot_index FROM seat_reservation_slot sl " +
            "JOIN seat s ON s.id = sl.seat_id WHERE s.room_id = #{roomId} AND sl.reserve_date = #{date} " +
            "AND sl.slot_index BETWEEN #{startSlot} AND #{endSlot}")
    List<SeatReservationSlot> listOccupied(@Param("roomId") Long roomId, @Param("date") LocalDate date,
                                           @Param("startSlot") int startSlot, @Param("endSlot") int endSlot);

    @Select("SELECT COUNT(*) FROM seat_reservation_slot WHERE seat_id = #{seatId} AND reserve_date = #{date} " +
            "AND slot_index BETWEEN #{startSlot} AND #{endSlot}")
    int countSeatSlots(@Param("seatId") Long seatId, @Param("date") LocalDate date,
                       @Param("startSlot") int startSlot, @Param("endSlot") int endSlot);

    @Select("SELECT COUNT(*) FROM seat_reservation_slot WHERE reserve_date = #{date} AND slot_index BETWEEN 1 AND 14")
    int countByDate(@Param("date") LocalDate date);

    @Select("SELECT reserve_date, slot_index, COUNT(*) AS cnt FROM seat_reservation_slot " +
            "WHERE reserve_date BETWEEN #{start} AND #{end} GROUP BY reserve_date, slot_index")
    List<Map<String, Object>> heatmap(@Param("start") LocalDate start, @Param("end") LocalDate end);
}
