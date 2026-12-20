DROP TABLE IF EXISTS agent_action_log;
DROP TABLE IF EXISTS agent_proposal;
DROP TABLE IF EXISTS agent_message;
DROP TABLE IF EXISTS agent_conversation;
DROP TABLE IF EXISTS kb_chunk;
DROP TABLE IF EXISTS kb_document;
DROP TABLE IF EXISTS sys_sequence;
DROP TABLE IF EXISTS time_slot;
DROP TABLE IF EXISTS notice;
DROP TABLE IF EXISTS message;
DROP TABLE IF EXISTS violation;
DROP TABLE IF EXISTS credit_log;
DROP TABLE IF EXISTS seat_reservation_slot;
DROP TABLE IF EXISTS seat_reservation;
DROP TABLE IF EXISTS seat;
DROP TABLE IF EXISTS seat_room;
DROP TABLE IF EXISTS borrow_record;
DROP TABLE IF EXISTS book_copy;
DROP TABLE IF EXISTS book;
DROP TABLE IF EXISTS sys_user;

CREATE TABLE sys_user (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_no VARCHAR(20) NOT NULL UNIQUE,
    password VARCHAR(100) NOT NULL,
    real_name VARCHAR(50) NOT NULL,
    role VARCHAR(16) NOT NULL,
    reader_type VARCHAR(16) NOT NULL DEFAULT 'UNDERGRAD',
    credit_score INT NOT NULL DEFAULT 100,
    status TINYINT NOT NULL DEFAULT 1,
    phone VARCHAR(20),
    email VARCHAR(100),
    last_login_time DATETIME,
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_role_status ON sys_user(role, status);

CREATE TABLE book (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    isbn VARCHAR(20) UNIQUE,
    title VARCHAR(200) NOT NULL,
    author VARCHAR(100) NOT NULL,
    publisher VARCHAR(100),
    category VARCHAR(32) NOT NULL,
    publish_year INT,
    price DECIMAL(8,2) NOT NULL DEFAULT 0.00,
    total_copies INT NOT NULL DEFAULT 0,
    available_copies INT NOT NULL DEFAULT 0,
    location VARCHAR(64),
    summary TEXT,
    status TINYINT NOT NULL DEFAULT 1,
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_book_title ON book(title);
CREATE INDEX idx_book_category ON book(category);
CREATE INDEX idx_book_status ON book(status);

CREATE TABLE book_copy (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    book_id BIGINT NOT NULL,
    barcode VARCHAR(32) NOT NULL UNIQUE,
    location VARCHAR(64),
    status TINYINT NOT NULL DEFAULT 0,
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_copy_book_status ON book_copy(book_id, status);

CREATE TABLE borrow_record (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    record_no VARCHAR(32) NOT NULL UNIQUE,
    user_id BIGINT NOT NULL,
    book_id BIGINT NOT NULL,
    copy_id BIGINT NOT NULL,
    borrow_date DATE NOT NULL,
    due_date DATE NOT NULL,
    return_date DATE,
    status VARCHAR(16) NOT NULL,
    renew_count TINYINT NOT NULL DEFAULT 0,
    fine_amount DECIMAL(8,2) NOT NULL DEFAULT 0,
    fine_status VARCHAR(16) NOT NULL DEFAULT 'NONE',
    channel VARCHAR(16) NOT NULL DEFAULT 'SELF',
    operator_id BIGINT,
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_borrow_user_status ON borrow_record(user_id, status);
CREATE INDEX idx_borrow_due ON borrow_record(status, due_date);
CREATE INDEX idx_borrow_book ON borrow_record(book_id);
CREATE INDEX idx_borrow_copy ON borrow_record(copy_id);

CREATE TABLE seat_room (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(64) NOT NULL,
    short_name VARCHAR(32),
    building VARCHAR(64) NOT NULL,
    floor INT NOT NULL,
    open_start TIME NOT NULL,
    open_end TIME NOT NULL,
    row_count INT NOT NULL DEFAULT 4,
    col_count INT NOT NULL DEFAULT 6,
    status TINYINT NOT NULL DEFAULT 1,
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE seat (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    room_id BIGINT NOT NULL,
    seat_no VARCHAR(16) NOT NULL,
    row_no INT NOT NULL,
    col_no INT NOT NULL,
    status TINYINT NOT NULL DEFAULT 1,
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (room_id, seat_no)
);

CREATE TABLE seat_reservation (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    reservation_no VARCHAR(32) NOT NULL UNIQUE,
    user_id BIGINT NOT NULL,
    room_id BIGINT NOT NULL,
    seat_id BIGINT NOT NULL,
    reserve_date DATE NOT NULL,
    start_slot TINYINT NOT NULL,
    end_slot TINYINT NOT NULL,
    start_time DATETIME NOT NULL,
    end_time DATETIME NOT NULL,
    status VARCHAR(16) NOT NULL,
    checkin_code VARCHAR(8) NOT NULL,
    checkin_time DATETIME,
    cancel_time DATETIME,
    remind_sent TINYINT NOT NULL DEFAULT 0,
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_resv_user_date ON seat_reservation(user_id, reserve_date);
CREATE INDEX idx_resv_seat_date ON seat_reservation(seat_id, reserve_date);
CREATE INDEX idx_resv_status_start ON seat_reservation(status, start_time);

CREATE TABLE seat_reservation_slot (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    reservation_id BIGINT NOT NULL,
    seat_id BIGINT NOT NULL,
    reserve_date DATE NOT NULL,
    slot_index TINYINT NOT NULL,
    UNIQUE (seat_id, reserve_date, slot_index)
);
CREATE INDEX idx_slot_reservation ON seat_reservation_slot(reservation_id);
CREATE INDEX idx_slot_date ON seat_reservation_slot(reserve_date, slot_index);

CREATE TABLE credit_log (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    delta INT NOT NULL,
    score_after INT NOT NULL,
    biz_type VARCHAR(32) NOT NULL,
    biz_id BIGINT NOT NULL,
    biz_date DATE NOT NULL,
    reason VARCHAR(200),
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (user_id, biz_type, biz_id, biz_date)
);
CREATE INDEX idx_credit_user ON credit_log(user_id, create_time);

CREATE TABLE violation (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    type VARCHAR(16) NOT NULL,
    biz_type VARCHAR(16) NOT NULL,
    biz_id BIGINT NOT NULL,
    target VARCHAR(200),
    deduct INT NOT NULL DEFAULT 0,
    status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    handler_id BIGINT,
    handle_time DATETIME,
    handle_remark VARCHAR(200),
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (type, biz_id)
);
CREATE INDEX idx_violation_user ON violation(user_id, create_time);

CREATE TABLE message (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    type VARCHAR(16) NOT NULL,
    title VARCHAR(200) NOT NULL,
    content TEXT NOT NULL,
    read_flag TINYINT NOT NULL DEFAULT 0,
    biz_type VARCHAR(16),
    biz_id BIGINT,
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_message_user ON message(user_id, read_flag, create_time);

CREATE TABLE notice (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(200) NOT NULL,
    type VARCHAR(16) NOT NULL DEFAULT 'SYSTEM',
    content TEXT NOT NULL,
    publisher_id BIGINT,
    status TINYINT NOT NULL DEFAULT 1,
    publish_time DATETIME,
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE time_slot (
    slot_index TINYINT PRIMARY KEY,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL
);

CREATE TABLE sys_sequence (
    biz_type VARCHAR(16) NOT NULL,
    seq_date DATE NOT NULL,
    seq_val INT NOT NULL DEFAULT 0,
    PRIMARY KEY (biz_type, seq_date)
);

CREATE TABLE agent_conversation (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    title VARCHAR(100),
    status TINYINT NOT NULL DEFAULT 1,
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_conv_user_time ON agent_conversation(user_id, update_time);

CREATE TABLE agent_message (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    conversation_id BIGINT NOT NULL,
    role VARCHAR(16) NOT NULL,
    content TEXT,
    citations_json TEXT,
    tool_calls_json TEXT,
    proposal_json TEXT,
    trace_id VARCHAR(64),
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_agent_msg_conv ON agent_message(conversation_id, id);

CREATE TABLE agent_proposal (
    id VARCHAR(64) PRIMARY KEY,
    user_id BIGINT NOT NULL,
    conversation_id BIGINT,
    room_id BIGINT NOT NULL,
    seat_id BIGINT NOT NULL,
    reserve_date DATE NOT NULL,
    start_slot TINYINT NOT NULL,
    end_slot TINYINT NOT NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    alternatives_json TEXT,
    reservation_id BIGINT,
    expires_at DATETIME NOT NULL,
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_proposal_user_status ON agent_proposal(user_id, status);
CREATE INDEX idx_proposal_expires ON agent_proposal(status, expires_at);

CREATE TABLE agent_action_log (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    conversation_id BIGINT,
    trace_id VARCHAR(64),
    tool_name VARCHAR(64) NOT NULL,
    request_json TEXT,
    response_json TEXT,
    success TINYINT NOT NULL DEFAULT 1,
    latency_ms INT,
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_action_user_time ON agent_action_log(user_id, create_time);
CREATE INDEX idx_action_tool ON agent_action_log(tool_name);

CREATE TABLE kb_document (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(200) NOT NULL,
    source VARCHAR(200) NOT NULL,
    version VARCHAR(32),
    status TINYINT NOT NULL DEFAULT 1,
    upload_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE kb_chunk (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    doc_id BIGINT NOT NULL,
    section VARCHAR(200),
    content TEXT NOT NULL,
    vector_id VARCHAR(128),
    chunk_index INT NOT NULL
);
