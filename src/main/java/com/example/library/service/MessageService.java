package com.example.library.service;

import com.example.library.common.PageResult;
import com.example.library.entity.Message;
import com.example.library.mapper.MessageMapper;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.util.List;

@Service
@RequiredArgsConstructor
public class MessageService {

    private final MessageMapper messageMapper;

    public void send(Long userId, String type, String title, String content, String bizType, Long bizId) {
        Message message = new Message();
        message.setUserId(userId);
        message.setType(type);
        message.setTitle(title);
        message.setContent(content);
        message.setBizType(bizType);
        message.setBizId(bizId);
        messageMapper.insert(message);
    }

    public PageResult<Message> page(Long userId, String type, Integer readFlag, int page, int size) {
        int offset = (Math.max(page, 1) - 1) * size;
        List<Message> list = messageMapper.list(userId, type, readFlag, size, offset);
        long total = messageMapper.count(userId, type, readFlag);
        return new PageResult<>(list, total, page, size);
    }

    public int unreadCount(Long userId) {
        return messageMapper.unreadCount(userId);
    }

    public void markRead(Long id, Long userId) {
        messageMapper.markRead(id, userId);
    }

    public void markAllRead(Long userId) {
        messageMapper.markAllRead(userId);
    }
}
