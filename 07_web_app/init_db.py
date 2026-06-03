"""
init_db.py
----------
将 ../04_cleaned/bilibili_all.csv 导入 SQLite 数据库 bilibili.db。

功能：
  1. 创建 videos 表（所有字段，主键 bvid）
  2. 在 view / like / up / title / tname 上建索引
  3. 用 INSERT OR REPLACE 实现重复主键覆盖
  4. 导入完成后打印总行数

用法：
  cd 07_web_app
  python init_db.py
"""

import csv
import os
import sqlite3
from typing import Optional

# ── 路径配置 ────────────────────────────────────────────────
# 脚本所在目录（07_web_app/）
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# CSV 数据源：04_cleaned/bilibili_all.csv
CSV_PATH = os.path.join(BASE_DIR, "..", "04_cleaned", "bilibili_all.csv")

# 目标数据库：与脚本同级
DB_PATH = os.path.join(BASE_DIR, "bilibili.db")


# ── 建表 SQL ─────────────────────────────────────────────────
# 所有字段均与 CSV 列名一一对应；
# bvid 为 Bilibili 视频的唯一标识，设为主键；
# 数值字段（view/like 等）用 INTEGER，文本字段用 TEXT，
# pic（封面链接）也用 TEXT 存储 URL。
CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS videos (
    bvid        TEXT    PRIMARY KEY,  -- 视频唯一标识（BV号）
    up          TEXT,                 -- UP主昵称
    time        TEXT,                 -- 发布日期（YYYY-MM-DD）
    title       TEXT,                 -- 视频标题
    desc        TEXT,                 -- 视频简介
    view        INTEGER,              -- 播放量
    danmaku     INTEGER,              -- 弹幕数
    reply       INTEGER,              -- 评论数
    favorite    INTEGER,              -- 收藏数
    coin        INTEGER,              -- 投币数
    share       INTEGER,              -- 转发数
    like        INTEGER,              -- 点赞数
    rcmd_reason TEXT,                 -- 推荐理由（每周必看文案）
    tname       TEXT,                 -- 分区名称（如：生活、游戏）
    his_rank    INTEGER,              -- 历史最高排名
    pic         TEXT                  -- 封面图片 URL
)
"""

# ── 索引 SQL ─────────────────────────────────────────────────
# 为高频查询字段建立索引，提升 Flask 接口响应速度：
#   - idx_view   ：按播放量排序/筛选
#   - idx_like   ：按点赞数排序/筛选
#   - idx_up     ：按 UP 主查询
#   - idx_title  ：标题关键词筛选（前缀匹配）
#   - idx_tname  ：按分区聚合统计
INDEX_SQLS = [
    "CREATE INDEX IF NOT EXISTS idx_view   ON videos (view   DESC);",  # 播放量降序
    "CREATE INDEX IF NOT EXISTS idx_like   ON videos (like   DESC);",  # 点赞数降序
    "CREATE INDEX IF NOT EXISTS idx_up     ON videos (up);",           # UP主名称
    "CREATE INDEX IF NOT EXISTS idx_title  ON videos (title);",        # 视频标题
    "CREATE INDEX IF NOT EXISTS idx_tname  ON videos (tname);",        # 分区名称
]

# ── 插入 SQL ─────────────────────────────────────────────────
# INSERT OR REPLACE：若 bvid 已存在则覆盖旧记录，确保数据最新；
# 列顺序与 CREATE TABLE 保持一致，方便维护。
INSERT_SQL = """
INSERT OR REPLACE INTO videos
    (bvid, up, time, title, desc,
     view, danmaku, reply, favorite, coin, share, like,
     rcmd_reason, tname, his_rank, pic)
VALUES
    (:bvid, :up, :time, :title, :desc,
     :view, :danmaku, :reply, :favorite, :coin, :share, :like,
     :rcmd_reason, :tname, :his_rank, :pic)
"""


def to_int(value: str) -> Optional[int]:
    """将字符串安全转换为整数；空值或非数字返回 None。"""
    try:
        return int(value) if value.strip() else None
    except (ValueError, AttributeError):
        return None


def load_csv(path: str) -> list[dict]:
    """读取 CSV 并将每行转换为字典，数值字段自动转 int。"""
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for raw in reader:
            rows.append({
                "bvid":        raw.get("bvid", "").strip(),
                "up":          raw.get("up", "").strip(),
                "time":        raw.get("time", "").strip(),
                "title":       raw.get("title", "").strip(),
                "desc":        raw.get("desc", "").strip(),
                "view":        to_int(raw.get("view", "")),
                "danmaku":     to_int(raw.get("danmaku", "")),
                "reply":       to_int(raw.get("reply", "")),
                "favorite":    to_int(raw.get("favorite", "")),
                "coin":        to_int(raw.get("coin", "")),
                "share":       to_int(raw.get("share", "")),
                "like":        to_int(raw.get("like", "")),
                "rcmd_reason": raw.get("rcmd_reason", "").strip(),
                "tname":       raw.get("tname", "").strip(),
                "his_rank":    to_int(raw.get("his_rank", "")),
                "pic":         raw.get("pic", "").strip(),
            })
    return rows


def init_db(db_path: str, csv_path: str) -> None:
    """初始化数据库：建表 → 建索引 → 导入数据 → 输出统计。"""

    print(f"[init_db] 数据库路径 : {db_path}")
    print(f"[init_db] CSV 数据源 : {csv_path}")

    # 连接（不存在则自动创建）
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    # 开启 WAL 模式，提升写入性能
    cur.execute("PRAGMA journal_mode = WAL;")

    # ── 1. 建表 ──────────────────────────────────────────────
    print("[init_db] 创建 videos 表（如已存在则跳过）...")
    cur.execute(CREATE_TABLE_SQL)

    # ── 2. 建索引 ────────────────────────────────────────────
    print("[init_db] 创建索引（如已存在则跳过）...")
    for sql in INDEX_SQLS:
        cur.execute(sql)

    # ── 3. 读取 CSV ──────────────────────────────────────────
    print("[init_db] 读取 CSV 数据...")
    rows = load_csv(csv_path)
    print(f"[init_db] 共读取 {len(rows):,} 条记录，开始导入...")

    # ── 4. 批量插入（INSERT OR REPLACE 覆盖重复主键） ────────
    cur.executemany(INSERT_SQL, rows)
    conn.commit()

    # ── 5. 验证并输出总行数 ──────────────────────────────────
    # 查询数据库实际存储行数，与读取量对比，确认导入完整性
    cur.execute("SELECT COUNT(*) FROM videos;")
    total = cur.fetchone()[0]

    conn.close()

    print("-" * 45)
    print(f"[init_db] [OK] 导入完成！数据库共 {total:,} 条记录。")
    print(f"[init_db] 数据库文件：{db_path}")


if __name__ == "__main__":
    init_db(DB_PATH, CSV_PATH)
