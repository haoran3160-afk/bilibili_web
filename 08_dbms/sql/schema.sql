-- COMP3013 DBMS Project
-- Bilibili Weekly Video Analytics and Management System
-- MySQL 8.x schema: normalized tables, constraints, indexes, and triggers.

DROP DATABASE IF EXISTS bilibili_dbms;
CREATE DATABASE bilibili_dbms
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
USE bilibili_dbms;

SET FOREIGN_KEY_CHECKS = 0;

DROP TABLE IF EXISTS admin_logs;
DROP TABLE IF EXISTS comments;
DROP TABLE IF EXISTS favorites;
DROP TABLE IF EXISTS video_tags;
DROP TABLE IF EXISTS tags;
DROP TABLE IF EXISTS video_statistics;
DROP TABLE IF EXISTS weekly_rankings;
DROP TABLE IF EXISTS weeks;
DROP TABLE IF EXISTS videos;
DROP TABLE IF EXISTS categories;
DROP TABLE IF EXISTS uploaders;
DROP TABLE IF EXISTS users;

SET FOREIGN_KEY_CHECKS = 1;

CREATE TABLE users (
    user_id           INT PRIMARY KEY,
    username          VARCHAR(80)  NOT NULL,
    password_hash     VARCHAR(255) NOT NULL,
    email             VARCHAR(120) NOT NULL,
    role              ENUM('user', 'admin') NOT NULL DEFAULT 'user',
    registration_date DATETIME NOT NULL,
    status            ENUM('active', 'disabled') NOT NULL DEFAULT 'active',
    UNIQUE KEY uk_users_username (username),
    UNIQUE KEY uk_users_email (email),
    INDEX idx_users_role (role)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE uploaders (
    uploader_id     INT PRIMARY KEY,
    uploader_name   VARCHAR(120) NOT NULL,
    bilibili_uid    VARCHAR(32),
    follower_count  INT NOT NULL DEFAULT 0,
    profile_url     VARCHAR(255),
    verified_status BOOLEAN NOT NULL DEFAULT FALSE,
    INDEX idx_uploaders_uid (bilibili_uid),
    INDEX idx_uploaders_name (uploader_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE categories (
    category_id     INT PRIMARY KEY,
    category_name   VARCHAR(80) NOT NULL,
    parent_category VARCHAR(80),
    description     VARCHAR(255),
    UNIQUE KEY uk_categories_name (category_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE videos (
    video_id     INT PRIMARY KEY,
    bvid         VARCHAR(32) NOT NULL,
    aid          VARCHAR(32),
    title        VARCHAR(255) NOT NULL,
    description  TEXT,
    publish_time DATETIME,
    duration     INT NOT NULL DEFAULT 0,
    category_id  INT NOT NULL,
    uploader_id  INT NOT NULL,
    video_url    VARCHAR(255),
    cover_url    VARCHAR(255),
    UNIQUE KEY uk_videos_bvid (bvid),
    INDEX idx_videos_title (title),
    INDEX idx_videos_publish_time (publish_time),
    INDEX idx_videos_category (category_id),
    INDEX idx_videos_uploader (uploader_id),
    CONSTRAINT fk_videos_category
        FOREIGN KEY (category_id) REFERENCES categories(category_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_videos_uploader
        FOREIGN KEY (uploader_id) REFERENCES uploaders(uploader_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE weeks (
    week_id     INT PRIMARY KEY,
    year        INT NOT NULL,
    week_number INT NOT NULL,
    start_date  DATE NOT NULL,
    end_date    DATE NOT NULL,
    subject     VARCHAR(120),
    UNIQUE KEY uk_weeks_year_number (year, week_number),
    INDEX idx_weeks_number (week_number)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE weekly_rankings (
    ranking_id    INT PRIMARY KEY,
    week_id       INT NOT NULL,
    video_id      INT NOT NULL,
    rank_position INT NOT NULL,
    reason        VARCHAR(500),
    selected_time DATETIME,
    UNIQUE KEY uk_week_rank_position (week_id, rank_position),
    UNIQUE KEY uk_week_video (week_id, video_id),
    INDEX idx_rankings_week (week_id),
    INDEX idx_rankings_video (video_id),
    CONSTRAINT fk_rankings_week
        FOREIGN KEY (week_id) REFERENCES weeks(week_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_rankings_video
        FOREIGN KEY (video_id) REFERENCES videos(video_id)
        ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE video_statistics (
    stat_id        INT PRIMARY KEY,
    video_id       INT NOT NULL,
    view_count     INT NOT NULL DEFAULT 0,
    like_count     INT NOT NULL DEFAULT 0,
    coin_count     INT NOT NULL DEFAULT 0,
    favorite_count INT NOT NULL DEFAULT 0,
    share_count    INT NOT NULL DEFAULT 0,
    comment_count  INT NOT NULL DEFAULT 0,
    danmaku_count  INT NOT NULL DEFAULT 0,
    record_date    DATETIME NOT NULL,
    UNIQUE KEY uk_stats_video_date (video_id, record_date),
    INDEX idx_stats_video_date (video_id, record_date),
    INDEX idx_stats_views (view_count DESC),
    CONSTRAINT fk_stats_video
        FOREIGN KEY (video_id) REFERENCES videos(video_id)
        ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE tags (
    tag_id      INT PRIMARY KEY,
    tag_name    VARCHAR(80) NOT NULL,
    description VARCHAR(255),
    UNIQUE KEY uk_tags_name (tag_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE video_tags (
    video_id INT NOT NULL,
    tag_id   INT NOT NULL,
    PRIMARY KEY (video_id, tag_id),
    INDEX idx_video_tags_tag (tag_id),
    CONSTRAINT fk_video_tags_video
        FOREIGN KEY (video_id) REFERENCES videos(video_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_video_tags_tag
        FOREIGN KEY (tag_id) REFERENCES tags(tag_id)
        ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE favorites (
    favorite_id   INT PRIMARY KEY,
    user_id       INT NOT NULL,
    video_id      INT NOT NULL,
    favorite_time DATETIME NOT NULL,
    UNIQUE KEY uk_favorites_user_video (user_id, video_id),
    INDEX idx_favorites_user (user_id),
    INDEX idx_favorites_video (video_id),
    CONSTRAINT fk_favorites_user
        FOREIGN KEY (user_id) REFERENCES users(user_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_favorites_video
        FOREIGN KEY (video_id) REFERENCES videos(video_id)
        ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE comments (
    comment_id   INT PRIMARY KEY,
    video_id     INT NOT NULL,
    user_id      INT NOT NULL,
    comment_text VARCHAR(500) NOT NULL,
    comment_time DATETIME NOT NULL,
    like_count   INT NOT NULL DEFAULT 0,
    INDEX idx_comments_video (video_id),
    INDEX idx_comments_user (user_id),
    INDEX idx_comments_time (comment_time),
    CONSTRAINT fk_comments_video
        FOREIGN KEY (video_id) REFERENCES videos(video_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_comments_user
        FOREIGN KEY (user_id) REFERENCES users(user_id)
        ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE admin_logs (
    log_id       INT PRIMARY KEY,
    admin_id     INT NOT NULL,
    action_type  ENUM('INSERT', 'UPDATE', 'DELETE', 'LOGIN', 'IMPORT') NOT NULL,
    target_table VARCHAR(80) NOT NULL,
    target_id    INT,
    action_time  DATETIME NOT NULL,
    INDEX idx_admin_logs_admin (admin_id),
    INDEX idx_admin_logs_time (action_time),
    CONSTRAINT fk_admin_logs_admin
        FOREIGN KEY (admin_id) REFERENCES users(user_id)
        ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

DELIMITER $$

CREATE TRIGGER trg_after_favorite_insert
AFTER INSERT ON favorites
FOR EACH ROW
BEGIN
    UPDATE video_statistics
    SET favorite_count = favorite_count + 1
    WHERE stat_id = (
        SELECT latest_stat_id FROM (
            SELECT stat_id AS latest_stat_id
            FROM video_statistics
            WHERE video_id = NEW.video_id
            ORDER BY record_date DESC
            LIMIT 1
        ) AS latest_stat
    );
END$$

CREATE TRIGGER trg_after_favorite_delete
AFTER DELETE ON favorites
FOR EACH ROW
BEGIN
    UPDATE video_statistics
    SET favorite_count = GREATEST(favorite_count - 1, 0)
    WHERE stat_id = (
        SELECT latest_stat_id FROM (
            SELECT stat_id AS latest_stat_id
            FROM video_statistics
            WHERE video_id = OLD.video_id
            ORDER BY record_date DESC
            LIMIT 1
        ) AS latest_stat
    );
END$$

DELIMITER ;
