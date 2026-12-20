package com.example.library.service;

import com.example.library.common.BizException;
import com.example.library.common.ErrorCode;
import com.example.library.dto.LoginDTO;
import com.example.library.dto.PasswordDTO;
import com.example.library.entity.SysUser;
import com.example.library.mapper.MessageMapper;
import com.example.library.mapper.UserMapper;
import com.example.library.security.JwtUtil;
import com.example.library.vo.LoginVO;
import com.example.library.vo.UserVO;
import lombok.RequiredArgsConstructor;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@RequiredArgsConstructor
public class AuthService {

    private final UserMapper userMapper;
    private final MessageMapper messageMapper;
    private final JwtUtil jwtUtil;
    private final BCryptPasswordEncoder passwordEncoder = new BCryptPasswordEncoder();

    @Transactional
    public LoginVO login(LoginDTO dto) {
        SysUser user = userMapper.findByUserNo(dto.getUserNo());
        if (user == null || !passwordEncoder.matches(dto.getPassword(), user.getPassword())) {
            throw new BizException(ErrorCode.UNAUTHORIZED, "账号或密码错误");
        }
        if (user.getStatus() == null || user.getStatus() != 1) {
            throw new BizException(ErrorCode.FORBIDDEN, "账号已停用，请联系管理员");
        }
        userMapper.updateLastLogin(user.getId());
        String token = jwtUtil.createToken(user.getId(), user.getUserNo(), user.getRole());
        return new LoginVO(token, toVO(user));
    }

    public UserVO me(Long userId) {
        SysUser user = userMapper.findById(userId);
        if (user == null) {
            throw new BizException(ErrorCode.UNAUTHORIZED, "用户不存在");
        }
        return toVO(user);
    }

    public void changePassword(Long userId, PasswordDTO dto) {
        SysUser user = userMapper.findById(userId);
        if (user == null || !passwordEncoder.matches(dto.getOldPassword(), user.getPassword())) {
            throw new BizException(ErrorCode.BAD_REQUEST, "原密码不正确");
        }
        userMapper.updatePassword(userId, passwordEncoder.encode(dto.getNewPassword()));
    }

    public void resetPassword(Long userId) {
        SysUser user = userMapper.findById(userId);
        if (user == null) {
            throw new BizException(ErrorCode.NOT_FOUND, "用户不存在");
        }
        userMapper.updatePassword(userId, passwordEncoder.encode("123456"));
    }

    public UserVO toVO(SysUser user) {
        UserVO vo = new UserVO();
        vo.setId(user.getId());
        vo.setUserNo(user.getUserNo());
        vo.setRealName(user.getRealName());
        vo.setRole(user.getRole());
        vo.setReaderType(BorrowRules.readerTypeOf(user));
        vo.setCreditScore(user.getCreditScore());
        vo.setStatus(user.getStatus());
        vo.setPhone(user.getPhone());
        vo.setEmail(user.getEmail());
        vo.setLastLoginTime(user.getLastLoginTime());
        vo.setUnreadCount(messageMapper.unreadCount(user.getId()));
        vo.setBorrowLimit(CreditService.borrowLimitOf(user));
        return vo;
    }
}
