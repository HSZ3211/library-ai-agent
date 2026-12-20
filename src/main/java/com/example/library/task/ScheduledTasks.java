package com.example.library.task;

import com.example.library.service.TaskService;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

@Slf4j
@Component
@RequiredArgsConstructor
public class ScheduledTasks {

    private final TaskService taskService;

    /** 每天 00:10 扫描逾期借阅并扣信用分。 */
    @Scheduled(cron = "0 10 0 * * ?", zone = "Asia/Shanghai")
    public void overdue() {
        log.info("overdue task start, affected={}", taskService.runOverdue());
    }

    /** 每 5 分钟处理签到超时（开始后 30 分钟未签到）。 */
    @Scheduled(cron = "0 */5 * * * ?", zone = "Asia/Shanghai")
    public void noShow() {
        log.info("no-show task start, affected={}", taskService.runNoShow());
    }

    /** 每 5 分钟把已经结束的预约标记为已完成。 */
    @Scheduled(cron = "30 */5 * * * ?", zone = "Asia/Shanghai")
    public void complete() {
        log.info("complete task start, affected={}", taskService.runComplete());
    }
}
