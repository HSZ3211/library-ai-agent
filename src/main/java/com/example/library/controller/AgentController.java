package com.example.library.controller;

import com.example.library.common.BizException;
import com.example.library.common.Result;
import com.example.library.common.UserContext;
import com.example.library.dto.AgentChatDTO;
import com.example.library.entity.AgentMessage;
import com.example.library.security.RequireRole;
import com.example.library.service.AgentService;
import com.example.library.vo.ChatVO;
import com.example.library.vo.ConversationVO;
import com.example.library.vo.ProposalVO;
import com.example.library.vo.ReservationVO;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.http.MediaType;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import javax.annotation.PreDestroy;
import javax.validation.Valid;
import java.io.IOException;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

@Slf4j
@RestController
@RequestMapping("/api/agent")
@RequiredArgsConstructor
@RequireRole({"STUDENT"})
public class AgentController {

    private final AgentService agentService;
    private final ExecutorService streamExecutor = Executors.newCachedThreadPool();

    @PostMapping("/chat")
    public Result<ChatVO> chat(@Valid @RequestBody AgentChatDTO dto) {
        return Result.ok(agentService.chat(UserContext.getUserId(), UserContext.getRole(), dto));
    }

    /**
     * 流式对话（SSE）：
     * event: delta -> {"text":"..."} 文本增量
     * event: done  -> ChatVO JSON（完整回复、引用、工具轨迹、提案）
     * event: error -> {"message":"..."} 错误说明
     */
    @PostMapping(value = "/chat/stream", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
    public SseEmitter chatStream(@Valid @RequestBody AgentChatDTO dto) {
        // 当前线程是请求线程，UserContext 为 ThreadLocal，必须在切到工作线程前取出
        Long userId = UserContext.getUserId();
        String role = UserContext.getRole();
        SseEmitter emitter = new SseEmitter(180_000L);
        AtomicBoolean closed = new AtomicBoolean(false);
        emitter.onTimeout(() -> {
            closed.set(true);
            emitter.complete();
        });
        emitter.onError(e -> closed.set(true));
        emitter.onCompletion(() -> closed.set(true));

        streamExecutor.execute(() -> {
            try {
                ChatVO vo = agentService.chatStream(userId, role, dto, delta -> {
                    if (closed.get()) {
                        return;
                    }
                    try {
                        emitter.send(SseEmitter.event()
                                .name("delta")
                                .data(Collections.singletonMap("text", delta), MediaType.APPLICATION_JSON));
                    } catch (IOException | IllegalStateException e) {
                        closed.set(true);
                    }
                });
                if (!closed.get()) {
                    emitter.send(SseEmitter.event().name("done").data(vo, MediaType.APPLICATION_JSON));
                }
                emitter.complete();
            } catch (BizException e) {
                sendError(emitter, closed, e.getMessage());
            } catch (Exception e) {
                log.error("stream chat failed", e);
                sendError(emitter, closed, "小渡暂时不可用，请稍后再试");
            }
        });
        return emitter;
    }

    private void sendError(SseEmitter emitter, AtomicBoolean closed, String message) {
        try {
            if (!closed.get()) {
                emitter.send(SseEmitter.event()
                        .name("error")
                        .data(Collections.singletonMap("message",
                                message == null || message.isEmpty() ? "小渡暂时不可用" : message),
                                MediaType.APPLICATION_JSON));
            }
        } catch (Exception ignored) {
            // 客户端已断开，无需再发送
        } finally {
            emitter.complete();
        }
    }

    @PreDestroy
    public void shutdownStreamExecutor() {
        streamExecutor.shutdownNow();
    }

    @GetMapping("/conversations")
    public Result<List<ConversationVO>> conversations() {
        return Result.ok(agentService.conversations(UserContext.getUserId()));
    }

    @GetMapping("/conversations/{id}")
    public Result<List<AgentMessage>> messages(@PathVariable Long id) {
        return Result.ok(agentService.messages(UserContext.getUserId(), id));
    }

    @DeleteMapping("/conversations/{id}")
    public Result<Void> delete(@PathVariable Long id) {
        agentService.deleteConversation(UserContext.getUserId(), id);
        return Result.ok();
    }

    @PostMapping("/proposals/{id}/confirm")
    public Result<ReservationVO> confirm(@PathVariable String id) {
        return Result.ok(agentService.confirmProposal(id, UserContext.getUserId()));
    }

    @PostMapping("/proposals/{id}/alternatives")
    public Result<ProposalVO> alternatives(@PathVariable String id) {
        return Result.ok(agentService.useAlternative(id, UserContext.getUserId()));
    }

    @PostMapping("/proposals/{id}/cancel")
    public Result<Void> cancel(@PathVariable String id) {
        agentService.cancelProposal(id, UserContext.getUserId());
        return Result.ok();
    }
}
