package com.example.library.util;

import com.example.library.mapper.SequenceMapper;
import lombok.RequiredArgsConstructor;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.stereotype.Component;

import java.security.SecureRandom;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.UUID;

@Component
@RequiredArgsConstructor
public class CodeGenerator {

    private static final ZoneId ZONE = ZoneId.of("Asia/Shanghai");
    private static final DateTimeFormatter DAY = DateTimeFormatter.ofPattern("yyyyMMdd");
    private static final DateTimeFormatter MINUTE = DateTimeFormatter.ofPattern("yyyyMMddHHmmss");
    private static final SecureRandom RANDOM = new SecureRandom();

    private final SequenceMapper sequenceMapper;

    public LocalDate today() {
        return LocalDate.now(ZONE);
    }

    public synchronized String next(String prefix, String bizType) {
        LocalDate today = today();
        int value = 0;
        boolean resolved = false;
        for (int attempt = 0; attempt < 3 && !resolved; attempt++) {
            Integer current = sequenceMapper.selectForUpdate(bizType, today);
            if (current == null) {
                try {
                    sequenceMapper.insert(bizType, today);
                    value = 1;
                    resolved = true;
                } catch (DuplicateKeyException e) {
                    // 并发事务已插入当天序列但尚未提交时，等其提交后重试“读取并自增”
                }
            } else {
                sequenceMapper.increment(bizType, today);
                value = current + 1;
                resolved = true;
            }
        }
        if (!resolved) {
            throw new IllegalStateException("生成业务编号失败，请重试");
        }
        return prefix + today.format(DAY) + String.format("%04d", value);
    }

    public String checkinCode() {
        return String.format("%06d", RANDOM.nextInt(1_000_000));
    }

    public String proposalId() {
        return "p_" + java.time.LocalDateTime.now(ZONE).format(MINUTE) + "_" + String.format("%04d", RANDOM.nextInt(10000));
    }

    public String traceId() {
        return "t_" + UUID.randomUUID().toString().replace("-", "").substring(0, 16);
    }
}
