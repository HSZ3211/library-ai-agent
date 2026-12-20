package com.example.library.service;

import com.example.library.common.BizException;
import com.example.library.common.ErrorCode;
import com.example.library.dto.ActionLogDTO;
import com.example.library.dto.AgentChatDTO;
import com.example.library.dto.ProposalCreateDTO;
import com.example.library.entity.*;
import com.example.library.mapper.*;
import com.example.library.util.CodeGenerator;
import com.example.library.vo.*;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.*;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.client.HttpStatusCodeException;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestTemplate;

import java.time.LocalDateTime;
import java.time.ZoneId;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Consumer;

@Slf4j
@Service
public class AgentService {

    private static final ZoneId ZONE = ZoneId.of("Asia/Shanghai");

    private final AgentConversationMapper conversationMapper;
    private final AgentMessageMapper agentMessageMapper;
    private final AgentProposalMapper proposalMapper;
    private final AgentActionLogMapper actionLogMapper;
    private final UserMapper userMapper;
    private final SeatRoomMapper roomMapper;
    private final SeatMapper seatMapper;
    private final SeatReservationMapper reservationMapper;
    private final ReservationService reservationService;
    private final RoomService roomService;
    private final CreditService creditService;
    private final CodeGenerator codeGenerator;
    private final ObjectMapper objectMapper;
    private final RestTemplate aiRestTemplate;
    private final String aiBaseUrl;
    private final String internalToken;
    private final int rateLimitPerHour;
    private final Map<Long, Deque<Long>> chatWindows = new ConcurrentHashMap<>();

    public AgentService(AgentConversationMapper conversationMapper,
                        AgentMessageMapper agentMessageMapper,
                        AgentProposalMapper proposalMapper,
                        AgentActionLogMapper actionLogMapper,
                        UserMapper userMapper,
                        SeatRoomMapper roomMapper,
                        SeatMapper seatMapper,
                        SeatReservationMapper reservationMapper,
                        ReservationService reservationService,
                        RoomService roomService,
                        CreditService creditService,
                        CodeGenerator codeGenerator,
                        ObjectMapper objectMapper,
                        @Qualifier("aiRestTemplate") RestTemplate aiRestTemplate,
                        @Value("${library.ai.base-url}") String aiBaseUrl,
                        @Value("${library.ai.internal-token}") String internalToken,
                        @Value("${library.agent.rate-limit-per-hour:20}") int rateLimitPerHour) {
        this.conversationMapper = conversationMapper;
        this.agentMessageMapper = agentMessageMapper;
        this.proposalMapper = proposalMapper;
        this.actionLogMapper = actionLogMapper;
        this.userMapper = userMapper;
        this.roomMapper = roomMapper;
        this.seatMapper = seatMapper;
        this.reservationMapper = reservationMapper;
        this.reservationService = reservationService;
        this.roomService = roomService;
        this.creditService = creditService;
        this.codeGenerator = codeGenerator;
        this.objectMapper = objectMapper;
        this.aiRestTemplate = aiRestTemplate;
        this.aiBaseUrl = aiBaseUrl;
        this.internalToken = internalToken;
        this.rateLimitPerHour = rateLimitPerHour;
    }

    public ChatVO chat(Long userId, String role, AgentChatDTO dto) {
        return doChat(userId, role, dto, null);
    }

    /** 流式对话：Python 端以 SSE 分片下发时通过 onDelta 回调文本增量，返回值与 chat() 相同。 */
    public ChatVO chatStream(Long userId, String role, AgentChatDTO dto, Consumer<String> onDelta) {
        return doChat(userId, role, dto, onDelta == null ? delta -> { } : onDelta);
    }

    private ChatVO doChat(Long userId, String role, AgentChatDTO dto, Consumer<String> onDelta) {
        checkRate(userId);
        SysUser user = userMapper.findById(userId);
        if (user == null) {
            throw new BizException(ErrorCode.UNAUTHORIZED, "用户不存在");
        }
        AgentConversation conversation = resolveConversation(userId, dto);
        List<Map<String, String>> history = buildHistory(conversation.getId());

        AgentMessage userMessage = new AgentMessage();
        userMessage.setConversationId(conversation.getId());
        userMessage.setRole("user");
        userMessage.setContent(dto.getMessage());
        userMessage.setTraceId(org.slf4j.MDC.get("traceId"));
        agentMessageMapper.insert(userMessage);

        String traceId = org.slf4j.MDC.get("traceId");
        if (traceId == null || traceId.isEmpty()) {
            traceId = codeGenerator.traceId();
        }
        String sessionId = dto.getSessionId() == null
                ? (conversation.getId() == null ? null : "s_" + conversation.getId()) : dto.getSessionId();

        Map<String, Object> request = new LinkedHashMap<>();
        request.put("userId", userId);
        request.put("role", role);
        request.put("realName", user.getRealName());
        request.put("userNo", user.getUserNo());
        request.put("creditScore", user.getCreditScore());
        request.put("conversationId", conversation.getId());
        request.put("sessionId", sessionId);
        request.put("message", dto.getMessage());
        request.put("traceId", traceId);
        request.put("history", history);

        Map<String, Object> response;
        try {
            HttpHeaders headers = new HttpHeaders();
            headers.setContentType(MediaType.APPLICATION_JSON);
            headers.set("X-Internal-Token", internalToken);
            headers.set("X-User-Id", String.valueOf(userId));
            headers.set("X-User-Role", role);
            headers.set("X-Trace-Id", traceId);
            if (onDelta == null) {
                ResponseEntity<Map> entity = aiRestTemplate.postForEntity(
                        aiBaseUrl + "/internal/agent/chat",
                        new HttpEntity<>(request, headers), Map.class);
                response = entity.getBody();
            } else {
                headers.setAccept(Collections.singletonList(MediaType.TEXT_EVENT_STREAM));
                response = callAiStream(aiBaseUrl + "/internal/agent/chat/stream", request, headers, onDelta);
            }
        } catch (BizException e) {
            throw e;
        } catch (HttpStatusCodeException e) {
            log.warn("AI service returned {}: {}", e.getStatusCode(), e.getResponseBodyAsString());
            throw new BizException(ErrorCode.AI_UNAVAILABLE, "AI 服务暂时不可用，请稍后重试或使用手动预约");
        } catch (ResourceAccessException e) {
            log.warn("AI service unreachable: {}", e.getMessage());
            throw new BizException(ErrorCode.AI_UNAVAILABLE, "AI 服务未启动或连接超时，请使用手动预约");
        } catch (Exception e) {
            log.error("AI chat failed", e);
            throw new BizException(ErrorCode.AI_UNAVAILABLE, "AI 服务调用失败");
        }
        if (response == null) {
            throw new BizException(ErrorCode.AI_UNAVAILABLE, "AI 服务返回为空");
        }

        String reply = Objects.toString(response.get("reply"), "抱歉，我暂时无法回答这个问题。");
        List<CitationVO> citations = convertList(response.get("citations"), new TypeReference<List<CitationVO>>() {
        });
        List<ToolTraceVO> toolTrace = convertList(response.get("toolTrace"), new TypeReference<List<ToolTraceVO>>() {
        });
        ProposalVO proposal = convertObject(response.get("proposal"), ProposalVO.class);

        AgentMessage assistant = new AgentMessage();
        assistant.setConversationId(conversation.getId());
        assistant.setRole("assistant");
        assistant.setContent(reply);
        assistant.setCitationsJson(toJson(citations));
        assistant.setToolCallsJson(toJson(toolTrace));
        assistant.setProposalJson(toJson(proposal));
        assistant.setTraceId(Objects.toString(response.get("traceId"), traceId));
        agentMessageMapper.insert(assistant);
        conversationMapper.touch(conversation.getId());

        ChatVO vo = new ChatVO();
        vo.setConversationId(conversation.getId());
        vo.setSessionId(sessionId);
        vo.setReply(reply);
        vo.setCitations(citations);
        vo.setToolTrace(toolTrace);
        vo.setProposal(proposal);
        vo.setTraceId(assistant.getTraceId());
        return vo;
    }

    /**
     * 调用 Python 的流式接口，按 SSE 事件解析：
     * event: delta -> 回调增量文本；event: done -> 返回最终结果；event: error -> 抛出业务异常。
     */
    private Map<String, Object> callAiStream(String url, Map<String, Object> request, HttpHeaders headers,
                                             Consumer<String> onDelta) {
        Map<String, Object> result = aiRestTemplate.execute(url, HttpMethod.POST,
                req -> {
                    req.getHeaders().addAll(headers);
                    objectMapper.writeValue(req.getBody(), request);
                },
                resp -> {
                    if (resp.getBody() == null) {
                        return null;
                    }
                    MediaType contentType = resp.getHeaders().getContentType();
                    if (contentType != null && !MediaType.TEXT_EVENT_STREAM.isCompatibleWith(contentType)) {
                        // 兼容非流式响应（例如旧版 AI 服务）
                        String text = new String(resp.getBody().readAllBytes(), StandardCharsets.UTF_8);
                        if (text.trim().isEmpty()) {
                            return null;
                        }
                        Map<String, Object> body = objectMapper.readValue(text,
                                new TypeReference<Map<String, Object>>() { });
                        if (body.get("reply") != null) {
                            onDelta.accept(Objects.toString(body.get("reply"), ""));
                            return body;
                        }
                        Object dataNode = body.get("data");
                        if (dataNode instanceof Map && ((Map<?, ?>) dataNode).get("reply") != null) {
                            Map<String, Object> unwrapped = objectMapper.convertValue(dataNode,
                                    new TypeReference<Map<String, Object>>() { });
                            onDelta.accept(Objects.toString(unwrapped.get("reply"), ""));
                            return unwrapped;
                        }
                        throw new BizException(ErrorCode.AI_UNAVAILABLE,
                                Objects.toString(body.get("message"), "AI 服务调用失败"));
                    }
                    Map<String, Object> done = null;
                    String event = null;
                    StringBuilder data = new StringBuilder();
                    try (BufferedReader reader = new BufferedReader(
                            new InputStreamReader(resp.getBody(), StandardCharsets.UTF_8))) {
                        String line;
                        while ((line = reader.readLine()) != null) {
                            if (line.isEmpty()) {
                                if (data.length() > 0) {
                                    Map<String, Object> doneEvent = handleSseEvent(event, data.toString(), onDelta);
                                    if (doneEvent != null) {
                                        done = doneEvent;
                                    }
                                    event = null;
                                    data.setLength(0);
                                }
                                continue;
                            }
                            if (line.startsWith("event:")) {
                                event = line.substring(6).trim();
                            } else if (line.startsWith("data:")) {
                                if (data.length() > 0) {
                                    data.append('\n');
                                }
                                data.append(line.substring(5).trim());
                            }
                        }
                    }
                    if (data.length() > 0) {
                        Map<String, Object> doneEvent = handleSseEvent(event, data.toString(), onDelta);
                        if (doneEvent != null) {
                            done = doneEvent;
                        }
                    }
                    return done;
                });
        if (result == null) {
            throw new BizException(ErrorCode.AI_UNAVAILABLE, "AI 服务未返回结果");
        }
        return result;
    }

    private Map<String, Object> handleSseEvent(String event, String data, Consumer<String> onDelta) {
        if ("delta".equals(event)) {
            try {
                JsonNode node = objectMapper.readTree(data);
                String text = node.path("text").asText("");
                if (!text.isEmpty()) {
                    onDelta.accept(text);
                }
            } catch (Exception e) {
                log.debug("忽略无法解析的流式片段: {}", e.getMessage());
            }
            return null;
        }
        if ("error".equals(event)) {
            String message = "AI 服务调用失败";
            try {
                message = objectMapper.readTree(data).path("message").asText(message);
            } catch (Exception ignored) {
                // keep default message
            }
            throw new BizException(ErrorCode.AI_UNAVAILABLE, message);
        }
        if ("done".equals(event)) {
            try {
                JsonNode node = objectMapper.readTree(data);
                // 顶层 reply/proposal 已按 Java 的 LocalDateTime 格式转换过，优先使用顶层；
                // 仅当没有顶层字段时才退回 Result.data 包装。
                JsonNode target = node.has("reply")
                        ? node
                        : (node.path("data").isObject() ? node.get("data") : node);
                return objectMapper.convertValue(target, new TypeReference<Map<String, Object>>() { });
            } catch (Exception e) {
                log.warn("解析流式最终结果失败: {}", e.getMessage());
                throw new BizException(ErrorCode.AI_UNAVAILABLE, "AI 服务返回格式异常");
            }
        }
        return null;
    }

    public List<ConversationVO> conversations(Long userId) {
        return conversationMapper.listMy(userId);
    }

    public List<AgentMessage> messages(Long userId, Long conversationId) {
        AgentConversation conversation = conversationMapper.findById(conversationId);
        if (conversation == null || !conversation.getUserId().equals(userId)) {
            throw new BizException(ErrorCode.NOT_FOUND, "会话不存在");
        }
        return agentMessageMapper.listByConversation(conversationId);
    }

    public void deleteConversation(Long userId, Long conversationId) {
        if (conversationMapper.softDelete(conversationId, userId) == 0) {
            throw new BizException(ErrorCode.NOT_FOUND, "会话不存在");
        }
    }

    @Transactional(rollbackFor = Exception.class)
    public ProposalVO createProposal(Long userId, ProposalCreateDTO dto) {
        ReservationService.Validated validated = reservationService.validate(
                userId, dto.getRoomId(), dto.getSeatId(), dto.getDate(),
                dto.getStartSlot(), dto.getEndSlot(), true);
        Seat seat = validated.seat;
        if (seat == null) {
            seat = reservationService.chooseSeat(dto.getRoomId(), dto.getDate(), dto.getStartSlot(), dto.getEndSlot());
        }
        List<AlternativesVO> alternatives = reservationService.alternatives(
                dto.getRoomId(), dto.getDate(), dto.getStartSlot(), dto.getEndSlot(), seat.getId());

        AgentProposal proposal = new AgentProposal();
        proposal.setId(codeGenerator.proposalId());
        proposal.setUserId(userId);
        proposal.setConversationId(dto.getConversationId());
        proposal.setRoomId(dto.getRoomId());
        proposal.setSeatId(seat.getId());
        proposal.setReserveDate(dto.getDate());
        proposal.setStartSlot(dto.getStartSlot());
        proposal.setEndSlot(dto.getEndSlot());
        proposal.setStatus("PENDING");
        proposal.setAlternativesJson(toJson(alternatives));
        proposal.setExpiresAt(LocalDateTime.now(ZONE).plusMinutes(10));
        proposalMapper.insert(proposal);
        return buildProposalVO(proposal);
    }

    public ProposalVO getProposal(Long userId, String proposalId) {
        AgentProposal proposal = proposalMapper.findById(proposalId);
        if (proposal == null || !proposal.getUserId().equals(userId)) {
            throw new BizException(ErrorCode.NOT_FOUND, "提案不存在");
        }
        return buildProposalVO(proposal);
    }

    @Transactional(noRollbackFor = BizException.class)
    public ReservationVO confirmProposal(String proposalId, Long userId) {
        AgentProposal proposal = proposalMapper.findForUpdate(proposalId);
        if (proposal == null || !proposal.getUserId().equals(userId)) {
            throw new BizException(ErrorCode.NOT_FOUND, "提案不存在");
        }
        if ("CONFIRMED".equals(proposal.getStatus())) {
            return reservationService.requireVO(proposal.getReservationId());
        }
        if (!"PENDING".equals(proposal.getStatus())) {
            if ("EXPIRED".equals(proposal.getStatus())) {
                throw new BizException(ErrorCode.PROPOSAL_EXPIRED, "提案已过期，请重新发起预约");
            }
            throw new BizException(ErrorCode.STATE_INVALID, "提案已失效，请重新发起预约");
        }
        if (LocalDateTime.now(ZONE).isAfter(proposal.getExpiresAt())) {
            proposalMapper.updateStatus(proposalId, "EXPIRED");
            throw new BizException(ErrorCode.PROPOSAL_EXPIRED, "提案已过期，请重新发起预约");
        }
        try {
            ReservationService.Validated validated = reservationService.validate(
                    userId, proposal.getRoomId(), proposal.getSeatId(), proposal.getReserveDate(),
                    proposal.getStartSlot(), proposal.getEndSlot(), true);
            ReservationVO vo = reservationService.insertReservation(userId, validated.room, validated.seat,
                    proposal.getReserveDate(), proposal.getStartSlot(), proposal.getEndSlot());
            proposalMapper.markConfirmed(proposalId, vo.getId());
            return vo;
        } catch (BizException e) {
            if (e.getCode() == ErrorCode.SEAT_CONFLICT) {
                List<AlternativesVO> alternatives = reservationService.alternatives(
                        proposal.getRoomId(), proposal.getReserveDate(),
                        proposal.getStartSlot(), proposal.getEndSlot(), proposal.getSeatId());
                proposalMapper.updateAlternatives(proposalId, toJson(alternatives));
                proposalMapper.updateStatus(proposalId, "CONFLICT");
                Map<String, Object> data = new HashMap<>();
                data.put("proposalId", proposalId);
                data.put("alternatives", alternatives);
                throw new BizException(ErrorCode.SEAT_CONFLICT, e.getMessage(), data);
            }
            throw e;
        }
    }

    @Transactional(rollbackFor = Exception.class)
    public ProposalVO useAlternative(String proposalId, Long userId) {
        AgentProposal old = proposalMapper.findById(proposalId);
        if (old == null || !old.getUserId().equals(userId)) {
            throw new BizException(ErrorCode.NOT_FOUND, "提案不存在");
        }
        if (!"PENDING".equals(old.getStatus()) && !"CONFLICT".equals(old.getStatus())) {
            throw new BizException(ErrorCode.STATE_INVALID, "当前提案状态不可更换座位");
        }
        List<AlternativesVO> alternatives = parseAlternatives(old.getAlternativesJson());
        if (alternatives.isEmpty()) {
            throw new BizException(ErrorCode.SEAT_CONFLICT, "没有更多备选座位了，请重新发起预约");
        }
        boolean hadConflict = false;
        for (int i = 0; i < alternatives.size(); i++) {
            AlternativesVO alt = alternatives.get(i);
            ProposalCreateDTO dto = new ProposalCreateDTO();
            dto.setRoomId(old.getRoomId());
            dto.setSeatId(alt.getSeatId());
            dto.setDate(old.getReserveDate());
            dto.setStartSlot(old.getStartSlot());
            dto.setEndSlot(old.getEndSlot());
            dto.setConversationId(old.getConversationId());
            try {
                ProposalVO created = createProposal(userId, dto);
                // 只保留原备选列表中尚未尝试且当前仍可用的座位，避免把刚换走的座位又算回备选，
                // 否则“换一个座位”会在前两个座位之间来回切换。
                List<AlternativesVO> remaining = new ArrayList<>();
                for (int j = i + 1; j < alternatives.size(); j++) {
                    AlternativesVO cand = alternatives.get(j);
                    if (reservationService.isSeatAvailable(cand.getSeatId(), old.getReserveDate(),
                            old.getStartSlot(), old.getEndSlot())) {
                        remaining.add(cand);
                    }
                }
                proposalMapper.updateAlternatives(created.getProposalId(), toJson(remaining));
                created.setAlternatives(remaining);
                proposalMapper.updateStatus(proposalId, "CONFLICT");
                return created;
            } catch (BizException e) {
                if (e.getCode() != ErrorCode.SEAT_CONFLICT) {
                    throw e;
                }
                hadConflict = true;
            }
        }
        throw new BizException(ErrorCode.SEAT_CONFLICT,
                hadConflict ? "备选座位也已被占用，请重新发起预约" : "没有更多备选座位了，请重新发起预约");
    }

    @Transactional
    public void cancelProposal(String proposalId, Long userId) {
        AgentProposal proposal = proposalMapper.findById(proposalId);
        if (proposal == null || !proposal.getUserId().equals(userId)) {
            throw new BizException(ErrorCode.NOT_FOUND, "提案不存在");
        }
        if ("CONFIRMED".equals(proposal.getStatus())) {
            throw new BizException(ErrorCode.STATE_INVALID, "提案已确认，请到我的预约中处理");
        }
        proposalMapper.updateStatus(proposalId, "CANCELLED");
    }

    public AgentStatusVO userStatus(Long userId) {
        SysUser user = userMapper.findById(userId);
        if (user == null) {
            throw new BizException(ErrorCode.NOT_FOUND, "用户不存在");
        }
        CreditInfoVO info = creditService.info(userId);
        AgentStatusVO vo = new AgentStatusVO();
        vo.setUserId(userId);
        vo.setRealName(user.getRealName());
        vo.setUserNo(user.getUserNo());
        vo.setCreditScore(info.getCreditScore());
        vo.setBorrowLimit(info.getBorrowLimit());
        vo.setActiveBorrows(info.getActiveBorrows());
        vo.setOverdueCount(info.getOverdueCount());
        vo.setUnpaidFine(info.getUnpaidFine());
        vo.setCanBorrow(info.getCanBorrow());
        vo.setCanReserve(info.getCanReserve());
        vo.setStatusText(info.getSummary());
        return vo;
    }

    public void logAction(Long userId, ActionLogDTO dto) {
        AgentActionLog log = new AgentActionLog();
        log.setUserId(userId);
        log.setConversationId(dto.getConversationId());
        log.setTraceId(dto.getTraceId());
        log.setToolName(dto.getToolName());
        log.setRequestJson(dto.getRequestJson());
        log.setResponseJson(dto.getResponseJson());
        log.setSuccess(Boolean.TRUE.equals(dto.getSuccess()) ? 1 : 0);
        log.setLatencyMs(dto.getLatencyMs());
        actionLogMapper.insert(log);
    }

    public List<AgentActionLog> actionLogs(String toolName, int page, int size) {
        int offset = (Math.max(page, 1) - 1) * size;
        return actionLogMapper.list(toolName, offset, size);
    }

    public Map<String, Object> knowledgeDocs() {
        JsonNode body = callKnowledge(HttpMethod.GET, "/internal/agent/knowledge/docs");
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("total", body.path("total").asInt(0));
        result.put("chunks", objectMapper.convertValue(body.path("chunks"),
                new TypeReference<List<Map<String, Object>>>() { }));
        return result;
    }

    public Map<String, Object> rebuildKnowledge() {
        JsonNode body = callKnowledge(HttpMethod.POST, "/internal/agent/knowledge/rebuild");
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("ok", body.path("ok").asBoolean(false));
        result.put("chunks", body.path("chunks").asInt(0));
        return result;
    }

    private JsonNode callKnowledge(HttpMethod method, String path) {
        HttpHeaders headers = new HttpHeaders();
        headers.set("X-Internal-Token", internalToken);
        try {
            ResponseEntity<JsonNode> entity = aiRestTemplate.exchange(
                    aiBaseUrl + path, method, new HttpEntity<>(headers), JsonNode.class);
            JsonNode body = entity.getBody();
            if (body == null) {
                throw new BizException(ErrorCode.AI_UNAVAILABLE, "AI 服务返回为空");
            }
            return body;
        } catch (BizException e) {
            throw e;
        } catch (Exception e) {
            log.warn("AI knowledge request failed: {}", e.getMessage());
            throw new BizException(ErrorCode.AI_UNAVAILABLE, "AI 服务不可用，请确认已启动");
        }
    }

    private AgentConversation resolveConversation(Long userId, AgentChatDTO dto) {
        if (dto.getConversationId() != null) {
            AgentConversation conversation = conversationMapper.findById(dto.getConversationId());
            if (conversation == null || !conversation.getUserId().equals(userId)) {
                throw new BizException(ErrorCode.NOT_FOUND, "会话不存在");
            }
            return conversation;
        }
        String title = dto.getMessage().trim();
        if (title.length() > 30) title = title.substring(0, 30);
        AgentConversation conversation = new AgentConversation();
        conversation.setUserId(userId);
        conversation.setTitle(title);
        conversationMapper.insert(conversation);
        return conversation;
    }

    private List<Map<String, String>> buildHistory(Long conversationId) {
        List<AgentMessage> messages = agentMessageMapper.listByConversation(conversationId);
        List<Map<String, String>> history = new ArrayList<>();
        int from = Math.max(0, messages.size() - 8);
        for (int i = from; i < messages.size(); i++) {
            AgentMessage m = messages.get(i);
            if (!"user".equals(m.getRole()) && !"assistant".equals(m.getRole())) continue;
            Map<String, String> item = new LinkedHashMap<>();
            item.put("role", m.getRole());
            item.put("content", m.getContent());
            history.add(item);
        }
        return history;
    }

    private ProposalVO buildProposalVO(AgentProposal p) {
        ProposalVO vo = new ProposalVO();
        vo.setProposalId(p.getId());
        vo.setRoomId(p.getRoomId());
        vo.setSeatId(p.getSeatId());
        vo.setDate(p.getReserveDate());
        vo.setStartSlot(p.getStartSlot());
        vo.setEndSlot(p.getEndSlot());
        vo.setStatus(p.getStatus());
        vo.setExpiresAt(p.getExpiresAt());
        vo.setReservationId(p.getReservationId());
        SeatRoom room = roomMapper.findById(p.getRoomId());
        if (room != null) vo.setRoomName(room.getName());
        Seat seat = seatMapper.findById(p.getSeatId());
        if (seat != null) vo.setSeatNo(seat.getSeatNo());
        List<TimeSlot> slots = roomService.timeSlots();
        for (TimeSlot s : slots) {
            if (s.getSlotIndex() == p.getStartSlot()) {
                vo.setStartTime(LocalDateTime.of(p.getReserveDate(), s.getStartTime()));
            }
            if (s.getSlotIndex() == p.getEndSlot()) {
                vo.setEndTime(LocalDateTime.of(p.getReserveDate(), s.getEndTime()));
            }
        }
        vo.setAlternatives(parseAlternatives(p.getAlternativesJson()));
        if (p.getReservationId() != null) {
            ReservationVO rv = reservationMapper.findVOById(p.getReservationId());
            if (rv != null) {
                vo.setReservationNo(rv.getReservationNo());
                vo.setCheckinCode(rv.getCheckinCode());
            }
        }
        return vo;
    }

    private List<AlternativesVO> parseAlternatives(String json) {
        if (json == null || json.isEmpty()) return new ArrayList<>();
        try {
            return objectMapper.readValue(json, new TypeReference<List<AlternativesVO>>() {
            });
        } catch (Exception e) {
            return new ArrayList<>();
        }
    }

    private <T> List<T> convertList(Object source, TypeReference<List<T>> type) {
        if (source == null) return new ArrayList<>();
        try {
            return objectMapper.convertValue(source, type);
        } catch (Exception e) {
            return new ArrayList<>();
        }
    }

    private <T> T convertObject(Object source, Class<T> type) {
        if (source == null) return null;
        try {
            JsonNode node = objectMapper.valueToTree(source);
            if (node.isNull() || node.isMissingNode()) return null;
            return objectMapper.treeToValue(node, type);
        } catch (Exception e) {
            log.warn("Cannot parse AI response field: {}", e.getMessage());
            return null;
        }
    }

    private String toJson(Object value) {
        try {
            return value == null ? null : objectMapper.writeValueAsString(value);
        } catch (Exception e) {
            return null;
        }
    }

    private void checkRate(Long userId) {
        long now = System.currentTimeMillis();
        // 长期运行时清理已过窗口的闲置用户，避免 chatWindows 只增不减。
        if (chatWindows.size() > 1000) {
            chatWindows.entrySet().removeIf(entry -> {
                Deque<Long> w = entry.getValue();
                synchronized (w) {
                    while (!w.isEmpty() && now - w.peekFirst() > 3600_000L) {
                        w.pollFirst();
                    }
                    return w.isEmpty();
                }
            });
        }
        Deque<Long> window = chatWindows.computeIfAbsent(userId, k -> new ArrayDeque<>());
        synchronized (window) {
            while (!window.isEmpty() && now - window.peekFirst() > 3600_000L) {
                window.pollFirst();
            }
            if (window.size() >= rateLimitPerHour) {
                throw new BizException(ErrorCode.RATE_LIMITED, "对话过于频繁，请稍后再试");
            }
            window.addLast(now);
        }
    }
}
