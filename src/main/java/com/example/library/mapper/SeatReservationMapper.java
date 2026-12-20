package com.example.library.mapper;

import com.example.library.entity.SeatReservation;
import com.example.library.vo.ReservationVO;
import org.apache.ibatis.annotations.*;

import java.time.LocalDate;
import java.time.LocalDateTime;
import java.util.List;

@Mapper
public interface SeatReservationMapper {

    @Insert("INSERT INTO seat_reservation (reservation_no, user_id, room_id, seat_id, reserve_date, start_slot, end_slot, start_time, end_time, " +
            "status, checkin_code, remind_sent, create_time, update_time) VALUES (#{reservationNo}, #{userId}, #{roomId}, #{seatId}, #{reserveDate}, " +
            "#{startSlot}, #{endSlot}, #{startTime}, #{endTime}, #{status}, #{checkinCode}, 0, NOW(), NOW())")
    @Options(useGeneratedKeys = true, keyProperty = "id")
    int insert(SeatReservation reservation);

    @Select("SELECT * FROM seat_reservation WHERE id = #{id}")
    SeatReservation findById(@Param("id") Long id);

    @Delete("DELETE FROM seat_reservation WHERE id = #{id}")
    int deleteById(@Param("id") Long id);

    @Select("SELECT * FROM seat_reservation WHERE id = #{id} AND user_id = #{userId}")
    SeatReservation findByIdAndUser(@Param("id") Long id, @Param("userId") Long userId);

    @Select("SELECT v.id, v.reservation_no, v.user_id, v.room_id, v.seat_id, v.reserve_date, v.start_slot, v.end_slot, " +
            "v.start_time, v.end_time, v.status, v.checkin_code, v.checkin_time, v.cancel_time, v.create_time, " +
            "r.name AS room_name, s.seat_no AS seat_no, u.real_name AS user_name, u.user_no AS user_no " +
            "FROM seat_reservation v JOIN seat_room r ON r.id = v.room_id JOIN seat s ON s.id = v.seat_id " +
            "JOIN sys_user u ON u.id = v.user_id WHERE v.id = #{id}")
    ReservationVO findVOById(@Param("id") Long id);

    @Select("<script>SELECT v.id, v.reservation_no, v.user_id, v.room_id, v.seat_id, v.reserve_date, v.start_slot, v.end_slot, " +
            "v.start_time, v.end_time, v.status, v.checkin_code, v.checkin_time, v.cancel_time, v.create_time, " +
            "r.name AS room_name, s.seat_no AS seat_no, u.real_name AS user_name, u.user_no AS user_no " +
            "FROM seat_reservation v JOIN seat_room r ON r.id = v.room_id JOIN seat s ON s.id = v.seat_id " +
            "JOIN sys_user u ON u.id = v.user_id WHERE v.user_id = #{userId} " +
            "<if test='status != null and status != \"\"'>AND v.status = #{status} </if>" +
            "ORDER BY v.start_time DESC</script>")
    List<ReservationVO> listMy(@Param("userId") Long userId, @Param("status") String status);

    @Select("<script>SELECT v.id, v.reservation_no, v.user_id, v.room_id, v.seat_id, v.reserve_date, v.start_slot, v.end_slot, " +
            "v.start_time, v.end_time, v.status, v.checkin_code, v.checkin_time, v.cancel_time, v.create_time, " +
            "r.name AS room_name, s.seat_no AS seat_no, u.real_name AS user_name, u.user_no AS user_no " +
            "FROM seat_reservation v JOIN seat_room r ON r.id = v.room_id JOIN seat s ON s.id = v.seat_id " +
            "JOIN sys_user u ON u.id = v.user_id WHERE 1=1 " +
            "<if test='date != null'>AND v.reserve_date = #{date} </if>" +
            "<if test='roomId != null'>AND v.room_id = #{roomId} </if>" +
            "<if test='status != null and status != \"\"'>AND v.status = #{status} </if>" +
            "<if test='keyword != null and keyword != \"\"'>AND (u.user_no LIKE CONCAT('%', #{keyword}, '%') OR u.real_name LIKE CONCAT('%', #{keyword}, '%') OR v.reservation_no LIKE CONCAT('%', #{keyword}, '%')) </if>" +
            "ORDER BY v.start_time DESC LIMIT #{size} OFFSET #{offset}</script>")
    List<ReservationVO> listAdmin(@Param("date") LocalDate date, @Param("roomId") Long roomId,
                                  @Param("status") String status, @Param("keyword") String keyword,
                                  @Param("offset") int offset, @Param("size") int size);

    @Select("<script>SELECT COUNT(*) FROM seat_reservation v JOIN sys_user u ON u.id = v.user_id WHERE 1=1 " +
            "<if test='date != null'>AND v.reserve_date = #{date} </if>" +
            "<if test='roomId != null'>AND v.room_id = #{roomId} </if>" +
            "<if test='status != null and status != \"\"'>AND v.status = #{status} </if>" +
            "<if test='keyword != null and keyword != \"\"'>AND (u.user_no LIKE CONCAT('%', #{keyword}, '%') OR u.real_name LIKE CONCAT('%', #{keyword}, '%') OR v.reservation_no LIKE CONCAT('%', #{keyword}, '%')) </if>" +
            "</script>")
    long countAdmin(@Param("date") LocalDate date, @Param("roomId") Long roomId,
                    @Param("status") String status, @Param("keyword") String keyword);

    @Select("SELECT COUNT(*) FROM seat_reservation WHERE user_id = #{userId} AND reserve_date = #{date} " +
            "AND status IN ('PENDING','CHECKED_IN','COMPLETED')")
    int countDaily(@Param("userId") Long userId, @Param("date") LocalDate date);

    @Select("SELECT COALESCE(SUM(end_slot - start_slot + 1), 0) FROM seat_reservation WHERE user_id = #{userId} " +
            "AND reserve_date = #{date} AND status IN ('PENDING','CHECKED_IN','COMPLETED')")
    int sumDailySlots(@Param("userId") Long userId, @Param("date") LocalDate date);

    @Select("SELECT COUNT(*) FROM seat_reservation WHERE user_id = #{userId} AND reserve_date = #{date} " +
            "AND status IN ('PENDING','CHECKED_IN','COMPLETED') AND start_slot <= #{endSlot} AND end_slot >= #{startSlot}")
    int countUserOverlap(@Param("userId") Long userId, @Param("date") LocalDate date,
                         @Param("startSlot") int startSlot, @Param("endSlot") int endSlot);

    @Update("UPDATE seat_reservation SET status = 'CANCELLED', cancel_time = NOW(), update_time = NOW() " +
            "WHERE id = #{id} AND status = 'PENDING'")
    int cancel(@Param("id") Long id);

    @Update("UPDATE seat_reservation SET status = 'CHECKED_IN', checkin_time = NOW(), update_time = NOW() " +
            "WHERE id = #{id} AND status = 'PENDING'")
    int checkin(@Param("id") Long id);

    @Update("UPDATE seat_reservation SET status = 'NO_SHOW', update_time = NOW() WHERE id = #{id} AND status = 'PENDING'")
    int markNoShow(@Param("id") Long id);

    @Update("UPDATE seat_reservation SET status = 'CANCELLED', cancel_time = NOW(), update_time = NOW() " +
            "WHERE id = #{id} AND status IN ('PENDING','CHECKED_IN')")
    int adminCancel(@Param("id") Long id);

    @Update("UPDATE seat_reservation SET status = 'COMPLETED', update_time = NOW() WHERE id = #{id} AND status = 'CHECKED_IN'")
    int markCompleted(@Param("id") Long id);

    @Select("SELECT * FROM seat_reservation WHERE status = 'PENDING' AND start_time < #{deadline}")
    List<SeatReservation> findNoShowCandidates(@Param("deadline") LocalDateTime deadline);

    @Select("SELECT * FROM seat_reservation WHERE status = 'CHECKED_IN' AND end_time < #{now}")
    List<SeatReservation> findCompleteCandidates(@Param("now") LocalDateTime now);

    @Select("SELECT COUNT(*) FROM seat_reservation WHERE reserve_date = #{date} AND status != 'CANCELLED'")
    long countToday(@Param("date") LocalDate date);

    @Select("SELECT COUNT(*) FROM seat_reservation WHERE status IN ('PENDING','CHECKED_IN')")
    long countActiveNow();
}
