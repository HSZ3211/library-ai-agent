package com.example.library.config;

import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

import java.time.Clock;
import java.time.Instant;
import java.time.ZoneId;

/**
 * 统一业务时钟（Asia/Shanghai）。
 * 默认跟随系统时间；测试可调用 setInstant 固定时间，验证“当天时段是否已开始”等规则。
 */
@Configuration
public class TimeConfig {

    public static final ZoneId ZONE = ZoneId.of("Asia/Shanghai");

    @Bean
    public AdjustableClock systemClock() {
        return new AdjustableClock(ZONE);
    }

    public static class AdjustableClock extends Clock {
        private final ZoneId zone;
        private volatile Instant fixedInstant;

        public AdjustableClock(ZoneId zone) {
            this.zone = zone;
        }

        public void setInstant(Instant instant) {
            this.fixedInstant = instant;
        }

        public void reset() {
            this.fixedInstant = null;
        }

        @Override
        public ZoneId getZone() {
            return zone;
        }

        @Override
        public Clock withZone(ZoneId zone) {
            return new AdjustableClock(zone);
        }

        @Override
        public Instant instant() {
            Instant fixed = fixedInstant;
            return fixed != null ? fixed : Instant.now();
        }
    }
}
