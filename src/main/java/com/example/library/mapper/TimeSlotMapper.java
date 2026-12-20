package com.example.library.mapper;

import com.example.library.entity.TimeSlot;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Select;

import java.util.List;

@Mapper
public interface TimeSlotMapper {

    @Select("SELECT * FROM time_slot ORDER BY slot_index")
    List<TimeSlot> findAll();
}
