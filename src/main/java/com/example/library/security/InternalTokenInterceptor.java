package com.example.library.security;

import com.example.library.common.BizException;
import com.example.library.common.ErrorCode;
import com.example.library.common.UserContext;
import com.example.library.entity.SysUser;
import com.example.library.mapper.UserMapper;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import org.springframework.web.servlet.HandlerInterceptor;

import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

@Component
@RequiredArgsConstructor
public class InternalTokenInterceptor implements HandlerInterceptor {

    @Value("${library.ai.internal-token}")
    private String internalToken;

    private final UserMapper userMapper;

    @Override
    public boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler) {
        String token = request.getHeader("X-Internal-Token");
        if (token == null || !MessageDigest.isEqual(token.getBytes(StandardCharsets.UTF_8),
                internalToken.getBytes(StandardCharsets.UTF_8))) {
            throw new BizException(ErrorCode.UNAUTHORIZED, "非法的内部调用");
        }
        String userIdHeader = request.getHeader("X-User-Id");
        if (userIdHeader != null && !userIdHeader.isEmpty()) {
            Long userId;
            try {
                userId = Long.valueOf(userIdHeader);
            } catch (NumberFormatException e) {
                throw new BizException(ErrorCode.UNAUTHORIZED, "非法的用户上下文");
            }
            SysUser user = userMapper.findById(userId);
            if (user == null || user.getStatus() == null || user.getStatus() != 1) {
                throw new BizException(ErrorCode.UNAUTHORIZED, "账号不存在或已停用");
            }
            UserContext.set(new UserContext.CurrentUser(user.getId(), user.getUserNo(), user.getRealName(), user.getRole()));
        }
        return true;
    }

    @Override
    public void afterCompletion(HttpServletRequest request, HttpServletResponse response, Object handler, Exception ex) {
        UserContext.clear();
    }
}
