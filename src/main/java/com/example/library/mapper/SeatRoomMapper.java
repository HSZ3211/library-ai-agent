package com.example.library.mapper;

import com.example.library.entity.SeatRoom;
import com.example.library.vo.RoomVO;
import org.apache.ibatis.annotations.*;

import java.util.List;

@Mapper
public interface SeatRoomMapper {

    @Select("SELECT r.id, r.name, r.short_name, r.building, r.floor, r.open_start, r.open_end, r.row_count, r.col_count, r.status, " +
            "(SELECT COUNT(*) FROM seat s WHERE s.room_id = r.id AND s.status = 1) AS total_seats " +
            "FROM seat_room r WHERE r.status = 1 ORDER BY r.id")
    List<RoomVO> listActive();

    @Select("SELECT r.id, r.name, r.short_name, r.building, r.floor, r.open_start, r.open_end, r.row_count, r.col_count, r.status, " +
            "(SELECT COUNT(*) FROM seat s WHERE s.room_id = r.id AND s.status = 1) AS total_seats " +
            "FROM seat_room r ORDER BY r.id")
    List<RoomVO> listAll();

    @Select("SELECT * FROM seat_room WHERE id = #{id}")
    SeatRoom findById(@Param("id") Long id);

    @Insert("INSERT INTO seat_room (name, short_name, building, floor, open_start, open_end, row_count, col_count, status, create_time, update_time) " +
            "VALUES (#{name}, #{shortName}, #{building}, #{floor}, #{openStart}, #{openEnd}, #{rowCount}, #{colCount}, #{status}, NOW(), NOW())")
    @Options(useGeneratedKeys = true, keyProperty = "id")
    int insert(SeatRoom room);

    @Update("UPDATE seat_room SET name=#{name}, short_name=#{shortName}, building=#{building}, floor=#{floor}, " +
            "open_start=#{openStart}, open_end=#{openEnd}, row_count=#{rowCount}, col_count=#{colCount}, update_time=NOW() WHERE id=#{id}")
    int update(SeatRoom room);

    @Update("UPDATE seat_room SET status=#{status}, update_time=NOW() WHERE id=#{id}")
    int updateStatus(@Param("id") Long id, @Param("status") int status);

    @Select("SELECT COUNT(*) FROM seat_room WHERE status = 1")
    long countActive();
}
