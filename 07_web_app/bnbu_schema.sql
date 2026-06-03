-- bnbu_schema.sql
-- BNBU 专区数据表结构，所有表均使用 IF NOT EXISTS 保证幂等

-- 视频主表：存储每个视频的最新状态
CREATE TABLE IF NOT EXISTS bnbu_videos (
    bvid            TEXT PRIMARY KEY,
    aid             INTEGER,
    cid             INTEGER,
    title           TEXT,
    description     TEXT,
    up_name         TEXT,
    up_mid          INTEGER,
    pubdate         TEXT,
    duration        INTEGER,
    tname           TEXT,
    pic             TEXT,
    source_keyword  TEXT,
    view            INTEGER DEFAULT 0,
    likes           INTEGER DEFAULT 0,
    coin            INTEGER DEFAULT 0,
    favorite        INTEGER DEFAULT 0,
    share           INTEGER DEFAULT 0,
    reply           INTEGER DEFAULT 0,
    danmaku         INTEGER DEFAULT 0,
    last_updated    TEXT
);

-- 每日快照表：记录历史趋势，唯一约束 (bvid, snapshot_date)
CREATE TABLE IF NOT EXISTS bnbu_snapshots (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    bvid          TEXT NOT NULL,
    snapshot_date TEXT NOT NULL,
    view          INTEGER DEFAULT 0,
    likes         INTEGER DEFAULT 0,
    coin          INTEGER DEFAULT 0,
    favorite      INTEGER DEFAULT 0,
    share         INTEGER DEFAULT 0,
    reply         INTEGER DEFAULT 0,
    danmaku       INTEGER DEFAULT 0,
    UNIQUE (bvid, snapshot_date)
);

-- 弹幕词频表：每次分析后清空重灌
CREATE TABLE IF NOT EXISTS bnbu_danmaku_words (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    word       TEXT NOT NULL,
    count      INTEGER DEFAULT 0,
    updated_at TEXT
);

-- 索引优化常用查询
CREATE INDEX IF NOT EXISTS idx_bnbu_videos_up   ON bnbu_videos (up_name);
CREATE INDEX IF NOT EXISTS idx_bnbu_videos_view ON bnbu_videos (view DESC);
CREATE INDEX IF NOT EXISTS idx_bnbu_snap_bvid   ON bnbu_snapshots (bvid);
CREATE INDEX IF NOT EXISTS idx_bnbu_snap_date   ON bnbu_snapshots (snapshot_date);
CREATE INDEX IF NOT EXISTS idx_bnbu_words_count ON bnbu_danmaku_words (count DESC);
