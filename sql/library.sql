-- 静读图书馆：MySQL 一键初始化脚本
-- 用法: mysql -uroot -p < sql/library.sql
-- 注意: 本脚本会先删除并重建业务表，仅用于演示/开发环境。

CREATE DATABASE IF NOT EXISTS library DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE library;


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


-- ===== 演示数据 =====
INSERT INTO time_slot (slot_index, start_time, end_time) VALUES
(1, '08:00:00', '09:00:00'), (2, '09:00:00', '10:00:00'),
(3, '10:00:00', '11:00:00'), (4, '11:00:00', '12:00:00'),
(5, '12:00:00', '13:00:00'), (6, '13:00:00', '14:00:00'),
(7, '14:00:00', '15:00:00'), (8, '15:00:00', '16:00:00'),
(9, '16:00:00', '17:00:00'), (10, '17:00:00', '18:00:00'),
(11, '18:00:00', '19:00:00'), (12, '19:00:00', '20:00:00'),
(13, '20:00:00', '21:00:00'), (14, '21:00:00', '22:00:00');

-- 密码统一为 123456，启动时由 DataInitializer 转为 BCrypt
INSERT INTO sys_user (id, user_no, password, real_name, role, reader_type, credit_score, status, phone, email) VALUES
(1, '2023001', '123456', '张小明', 'STUDENT', 'UNDERGRAD', 100, 1, '13800000001', 'zhangxm@example.com'),
(2, '2023002', '123456', '李小雨', 'STUDENT', 'UNDERGRAD', 55, 1, '13800000002', 'lixy@example.com'),
(3, '2023003', '123456', '王浩然', 'STUDENT', 'GRADUATE', 78, 1, '13800000003', 'wanghr@example.com'),
(4, 'lib01', '123456', '陈馆员', 'LIBRARIAN', 'STAFF', 100, 1, '13900000001', 'chen@example.com'),
(5, 'admin', '123456', '系统管理员', 'ADMIN', 'STAFF', 100, 1, '13900000002', 'admin@example.com'),
(6, '2023004', '123456', '赵思研', 'STUDENT', 'GRADUATE', 100, 1, '13800000004', 'zhaosy@example.com');

INSERT INTO book (id, isbn, title, author, publisher, category, publish_year, price, total_copies, available_copies, location, summary, status) VALUES
(1, '9787111213826', 'Java编程思想（第4版）', 'Bruce Eckel', '机械工业出版社', '计算机', 2007, 108.00, 3, 2, '三楼A区', 'Java 领域的经典著作，系统讲解面向对象程序设计与 Java 语言核心机制。', 1),
(2, '9787115428028', '深入理解计算机系统', 'Randal E. Bryant', '人民邮电出版社', '计算机', 2016, 139.00, 2, 1, '三楼A区', '从程序员视角理解计算机系统，覆盖数据表示、汇编、存储层次与并发。', 1),
(3, '9787111544937', '算法导论（原书第3版）', 'Thomas H. Cormen', '机械工业出版社', '计算机', 2013, 128.00, 4, 4, '三楼B区', '算法领域的权威教材，系统介绍算法设计与复杂度分析。', 1),
(4, '9787302562109', '数据结构（C语言版）', '严蔚敏', '清华大学出版社', '计算机', 2020, 45.00, 5, 5, '三楼B区', '国内高校广泛采用的数据结构教材，涵盖线性表、树、图与查找排序。', 1),
(5, '9787020002207', '红楼梦', '曹雪芹', '人民文学出版社', '文学', 2008, 59.70, 4, 4, '四楼A区', '中国古典小说巅峰之作，以贾府兴衰展现封建社会百态。', 1),
(6, '9787506365437', '活着', '余华', '作家出版社', '文学', 2012, 39.50, 3, 3, '四楼A区', '讲述福贵一生的苦难与坚韧，是对生命意义的深沉追问。', 1),
(7, '9787208061644', '万历十五年', '黄仁宇', '上海人民出版社', '历史', 2007, 28.00, 2, 2, '四楼B区', '以万历十五年为切口，剖析明代政治与社会结构的深层问题。', 1),
(8, '9787508647357', '人类简史', '尤瓦尔·赫拉利', '中信出版社', '历史', 2014, 68.00, 3, 3, '四楼B区', '从认知革命、农业革命到科学革命，重新理解人类的演化历程。', 1),
(9, '9787115546081', '深度学习', 'Ian Goodfellow', '人民邮电出版社', '计算机', 2017, 168.00, 2, 2, '三楼C区', '深度学习领域的奠基性教材，覆盖数学基础、网络结构与前沿方法。', 1),
(10, '9787544253994', '百年孤独', '加西亚·马尔克斯', '南海出版公司', '文学', 2011, 55.00, 2, 2, '四楼A区', '魔幻现实主义代表作，书写布恩迪亚家族七代人的传奇与孤独。', 1);

INSERT INTO book_copy (id, book_id, barcode, location, status) VALUES
(1, 1, 'BC000001', '三楼A区-01', 1),
(2, 1, 'BC000002', '三楼A区-01', 0),
(3, 1, 'BC000003', '三楼A区-01', 0),
(4, 2, 'BC000004', '三楼A区-02', 1),
(5, 2, 'BC000005', '三楼A区-02', 0),
(6, 3, 'BC000006', '三楼B区-01', 0),
(7, 3, 'BC000007', '三楼B区-01', 0),
(8, 3, 'BC000008', '三楼B区-01', 0),
(9, 3, 'BC000009', '三楼B区-01', 0),
(10, 4, 'BC000010', '三楼B区-02', 0),
(11, 4, 'BC000011', '三楼B区-02', 0),
(12, 4, 'BC000012', '三楼B区-02', 0),
(13, 4, 'BC000013', '三楼B区-02', 0),
(14, 4, 'BC000014', '三楼B区-02', 0),
(15, 5, 'BC000015', '四楼A区-01', 0),
(16, 5, 'BC000016', '四楼A区-01', 0),
(17, 5, 'BC000017', '四楼A区-01', 0),
(18, 5, 'BC000018', '四楼A区-01', 0),
(19, 6, 'BC000019', '四楼A区-02', 0),
(20, 6, 'BC000020', '四楼A区-02', 0),
(21, 6, 'BC000021', '四楼A区-02', 0),
(22, 7, 'BC000022', '四楼B区-01', 0),
(23, 7, 'BC000023', '四楼B区-01', 0),
(24, 8, 'BC000024', '四楼B区-02', 0),
(25, 8, 'BC000025', '四楼B区-02', 0),
(26, 8, 'BC000026', '四楼B区-02', 0),
(27, 9, 'BC000027', '三楼C区-01', 0),
(28, 9, 'BC000028', '三楼C区-01', 0),
(29, 10, 'BC000029', '四楼A区-03', 0),
(30, 10, 'BC000030', '四楼A区-03', 0);

INSERT INTO seat_room (id, name, short_name, building, floor, open_start, open_end, row_count, col_count, status) VALUES
(1, '图书馆三层自习室', '三层', '图书馆', 3, '08:00:00', '22:00:00', 4, 6, 1),
(2, '图书馆四层自习室', '四层', '图书馆', 4, '08:00:00', '22:00:00', 5, 6, 1),
(3, '图书馆五层自习室', '五层', '图书馆', 5, '08:30:00', '21:30:00', 3, 6, 1),
(4, '教学楼A201自习室', 'A201', '教学楼', 2, '08:00:00', '22:00:00', 4, 8, 1);

INSERT INTO borrow_record (id, record_no, user_id, book_id, copy_id, borrow_date, due_date, return_date, status, renew_count, fine_amount, fine_status, channel) VALUES
(1, 'B20261201001', 1, 1, 1, DATE_ADD(CURRENT_DATE, INTERVAL -5 DAY), DATE_ADD(CURRENT_DATE, INTERVAL 25 DAY), NULL, 'BORROWED', 0, 0.00, 'NONE', 'SELF'),
(2, 'B20261120002', 3, 2, 4, DATE_ADD(CURRENT_DATE, INTERVAL -93 DAY), DATE_ADD(CURRENT_DATE, INTERVAL -3 DAY), NULL, 'OVERDUE', 0, 0.30, 'UNPAID', 'SELF');

INSERT INTO notice (title, type, content, publisher_id, status, publish_time) VALUES
('关于自习室签到规则的说明', 'SYSTEM', '请读者在预约开始后 30 分钟内使用 6 位签到码签到，逾期未签到将判定为爽约并扣除 10 分信用分。', 5, 1, CURRENT_TIMESTAMP),
('图书馆延长开放时间通知', 'SYSTEM', '图书馆三层、四层自习室每日开放至 22:00，五层开放至 21:30，请合理安排学习时间。', 5, 1, CURRENT_TIMESTAMP),
('逾期图书占用费标准', 'SYSTEM', '图书逾期按 0.10 元/天/本计收超期占用费，累计不超过书价；学生读者欠款达 1 元、教职工读者达 5 元时系统自动锁定借阅权限，缴清欠款后方可借书。', 5, 1, CURRENT_TIMESTAMP);
