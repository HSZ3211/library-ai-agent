package com.example.library.common;

public final class ErrorCode {
    public static final int BAD_REQUEST = 40001;
    public static final int UNAUTHORIZED = 40100;
    public static final int FORBIDDEN = 40300;
    public static final int NOT_FOUND = 40400;
    public static final int METHOD_NOT_ALLOWED = 40500;
    public static final int COPY_UNAVAILABLE = 40901;
    public static final int SEAT_CONFLICT = 40902;
    public static final int LIMIT_EXCEEDED = 40903;
    public static final int CREDIT_LOW = 40904;
    public static final int UNPAID_OR_OVERDUE = 40905;
    public static final int STATE_INVALID = 40906;
    public static final int PROPOSAL_EXPIRED = 41001;
    public static final int RATE_LIMITED = 42900;
    public static final int AI_UNAVAILABLE = 50300;
    public static final int SERVER_ERROR = 50000;

    private ErrorCode() {
    }

    public static int httpStatus(int code) {
        if (code == BAD_REQUEST) return 400;
        if (code == UNAUTHORIZED) return 401;
        if (code == FORBIDDEN) return 403;
        if (code == NOT_FOUND) return 404;
        if (code == METHOD_NOT_ALLOWED) return 405;
        if (code >= 40901 && code <= 40906) return 409;
        if (code == PROPOSAL_EXPIRED) return 410;
        if (code == RATE_LIMITED) return 429;
        if (code == AI_UNAVAILABLE) return 503;
        return 500;
    }
}
