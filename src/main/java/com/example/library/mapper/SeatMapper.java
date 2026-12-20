package com.example.library.mapper;

import com.example.library.entity.Seat;
import org.apache.ibatis.annotations.*;

import java.util.List;

@Mapper
public interface SeatMapper {

    @Select("SELECT * FROM seat WHERE room_id = #{roomId} ORDER BY row_no, col_no")
    List<Seat> listByRoom(@Param("roomId") Long roomId);

    @Select("SELECT * FROM seat WHERE room_id = #{roomId} AND status = 1 ORDER BY row_no, col_no")
    List<Seat> listActiveByRoom(@Param("roomId") Long roomId);

    @Select("SELECT * FROM seat WHERE id = #{id}")
    Seat findById(@Param("id") Long id);

    @Update("UPDATE seat SET status = #{status}, update_time = NOW() WHERE id = #{id}")
    int updateStatus(@Param("id") Long id, @Param("status") int status);

    @Select("SELECT COUNT(*) FROM seat WHERE room_id = #{roomId} AND status = 1")
    int countActiveByRoom(@Param("roomId") Long roomId);

    @Insert("INSERT INTO seat (room_id, seat_no, row_no, col_no, status, create_time, update_time) " +
            "VALUES (#{roomId}, #{seatNo}, #{rowNo}, #{colNo}, #{status}, NOW(), NOW())")
    int insert(Seat seat);
}
