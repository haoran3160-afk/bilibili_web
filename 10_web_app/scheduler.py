"""BNBU 数据定时更新任务

本模块负责：
1. 初始化 BNBU 专属数据表（bnbu_videos / bnbu_snapshots / bnbu_danmaku_words）
2. 将爬虫产出的 latest_snapshot.json 和弹幕词云 CSV 导入 SQLite
3. 通过 APScheduler 注册每日 03:00 的定时任务，串联爬虫→分析→入库完整流程
"""

import json
import sqlite3
import subprocess
import sys
import csv
from datetime import datetime
from pathlib import Path

from flask_apscheduler import APScheduler


# ---------------------------------------------------------------------------
# 路径常量
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).parent.parent.resolve()
DB_PATH = Path(__file__).parent / 'bilibili.db'
SNAPSHOT_PATH = BASE_DIR / '02_data_bnbu' / 'latest_snapshot.json'
DANMAKU_DIR = BASE_DIR / '02_data_bnbu' / 'danmaku'
WORDCLOUD_CSV = BASE_DIR / '08_static_result' / 'bnbu' / 'danmaku_wordcloud.csv'
CRAWLER_SCRIPT = BASE_DIR / '01_crawler' / 'bnbu_crawler' / 'run_once.py'
ANALYSIS_SCRIPT = BASE_DIR / '07_extra_analysis' / 'bnbu_deep_analysis.py'
SCHEMA_FILE = Path(__file__).parent / 'bnbu_schema.sql'


# ---------------------------------------------------------------------------
# 数据库初始化
# ---------------------------------------------------------------------------

def init_bnbu_tables():
    """建立 BNBU 专属数据表（若已存在则跳过，保证幂等性）。

    读取同目录下的 bnbu_schema.sql，使用 executescript() 批量执行 DDL 语句。
    所有 CREATE TABLE 语句均应携带 IF NOT EXISTS 修饰符，确保重复调用不会
    破坏已有数据。
    
    调用时机：
        - 应用首次启动时（app.py 中 with app.app_context()）
        - 直接以脚本方式运行本文件时（__main__ 块）
    """
    conn = sqlite3.connect(DB_PATH)
    with open(SCHEMA_FILE, encoding='utf-8') as f:
        conn.executescript(f.read())
    conn.commit()
    conn.close()
    print("[OK] BNBU 数据表已就绪")


# ---------------------------------------------------------------------------
# 数据导入
# ---------------------------------------------------------------------------

def import_snapshot_to_db():
    """将 latest_snapshot.json 和弹幕词云 CSV 导入 SQLite 的三张表。

    处理对象：
        - bnbu_videos        ← latest_snapshot.json（每条视频的最新指标）
        - bnbu_snapshots     ← latest_snapshot.json（每天每视频一条趋势快照）
        - bnbu_danmaku_words ← danmaku_wordcloud.csv（全量词频，每次刷新）

    【设计决策一：bnbu_videos 使用 INSERT OR REPLACE】
        bnbu_videos 存储每个视频的**当前最新状态**，字段如播放量、点赞数会随
        时间不断变化。使用 REPLACE（即 INSERT OR REPLACE INTO）可在主键
        bvid 冲突时先删除旧行再插入新行，确保每次运行后表内始终只保留最新
        数值，不会出现数据过时的情况。

    【设计决策二：bnbu_snapshots 使用 INSERT OR IGNORE】
        bnbu_snapshots 以 (bvid, snapshot_date) 作为唯一约束，目的是记录
        每天的**历史快照**，用于后续绘制趋势折线图。使用 IGNORE 意味着：若
        当天已经导入过一次（同一天重复调用本函数时），跳过重复插入而不报错，
        保证同一天只记录一条快照，避免折线图出现重复数据点。

    【设计决策三：bnbu_danmaku_words 每次清空重灌】
        弹幕词云是对**全量弹幕**重新分词后的聚合结果，每次分析脚本运行都会
        输出一份完整的 danmaku_wordcloud.csv。若采用追加或 REPLACE 策略，
        历史上已被过滤掉的"垃圾词"（如噪声弹幕、一过性热词）会因旧记录残留
        而持续污染词云展示。因此每次导入前先 DELETE FROM 清空，确保词云始
        终反映最新一次分析的干净结果，不累积历史垃圾词。
    """
    if not SNAPSHOT_PATH.exists():
        print(f"⚠️  找不到 {SNAPSHOT_PATH}，跳过导入")
        return

    with open(SNAPSHOT_PATH, encoding='utf-8') as f:
        videos = json.load(f)

    today = datetime.now().strftime('%Y-%m-%d')
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # ------------------------------------------------------------------
    # 1. bnbu_videos：覆盖最新数值（REPLACE = DELETE + INSERT）
    #    主键 bvid 冲突时整行替换，确保每个视频始终只有一条最新记录。
    # ------------------------------------------------------------------
    for v in videos:
        cur.execute(
            """
            INSERT OR REPLACE INTO bnbu_videos
                (bvid, aid, cid, title, description, up_name, up_mid, pubdate,
                 duration, tname, pic, source_keyword,
                 view, likes, coin, favorite, share, reply, danmaku, last_updated)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                v['bvid'], v.get('aid', 0), v.get('cid', 0), v['title'],
                v.get('description', ''), v['up_name'], v.get('up_mid', 0),
                v.get('pubdate', ''), v.get('duration', 0), v.get('tname', ''),
                v.get('pic', ''), v.get('source_keyword', ''),
                v.get('view', 0), v.get('like', 0), v.get('coin', 0),
                v.get('favorite', 0), v.get('share', 0), v.get('reply', 0),
                v.get('danmaku', 0), today,
            ),
        )

    # ------------------------------------------------------------------
    # 2. bnbu_snapshots：每天每视频仅保留一条（IGNORE 防止当日重复插入）
    #    唯一约束为 (bvid, snapshot_date)；若当天已有记录则静默跳过，
    #    保证趋势数据每天仅有一个数据点，折线图不出现重复。
    # ------------------------------------------------------------------
    for v in videos:
        cur.execute(
            """
            INSERT OR IGNORE INTO bnbu_snapshots
                (bvid, snapshot_date, view, likes, coin, favorite, share, reply, danmaku)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                v['bvid'], today,
                v.get('view', 0), v.get('like', 0), v.get('coin', 0),
                v.get('favorite', 0), v.get('share', 0), v.get('reply', 0),
                v.get('danmaku', 0),
            ),
        )

    # ------------------------------------------------------------------
    # 3. bnbu_danmaku_words：清空后重灌最新词频
    #    每次分析脚本均输出完整词频 CSV，旧记录若不清除会积累已被剔除的
    #    历史垃圾词，导致词云展示结果失真。因此先 DELETE 再批量 INSERT，
    #    确保词云数据与最新分析结果严格一致。
    # ------------------------------------------------------------------
    if WORDCLOUD_CSV.exists():
        cur.execute("DELETE FROM bnbu_danmaku_words")
        with open(WORDCLOUD_CSV, encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            now_iso = datetime.now().isoformat()
            for row in reader:
                cur.execute(
                    "INSERT INTO bnbu_danmaku_words (word, count, updated_at) VALUES (?, ?, ?)",
                    (row['word'], int(row['count']), now_iso),
                )

    conn.commit()
    conn.close()
    print(f"[OK] 导入 {len(videos)} 个视频、当天快照、弹幕词频")


# ---------------------------------------------------------------------------
# 定时任务主逻辑
# ---------------------------------------------------------------------------

def run_crawler_and_import():
    """定时任务入口：依次执行爬虫→深度分析→数据入库，构成完整的数据刷新流程。

    执行顺序：
        1. run_once.py      —— 爬取最新视频元数据与弹幕，输出 latest_snapshot.json
        2. bnbu_deep_analysis.py —— 对弹幕分词并生成词云 CSV、高燃时刻等静态结果
        3. import_snapshot_to_db() —— 将上述产出物写入 SQLite，供 API 查询

    异常处理：
        任一子步骤失败（subprocess.CalledProcessError 或其他异常）均会被捕获，
        打印错误信息后退出本次任务，不影响 APScheduler 下次触发。
    """
    print(f"\n[{datetime.now()}] 开始 BNBU 数据更新")
    try:
        # Step 1：运行爬虫
        subprocess.run([sys.executable, str(CRAWLER_SCRIPT)], check=True)

        # Step 2：运行深度分析（需在脚本所在目录执行，以正确解析相对路径）
        subprocess.run(
            [sys.executable, str(ANALYSIS_SCRIPT)],
            check=True,
            cwd=str(ANALYSIS_SCRIPT.parent),
        )

        # Step 3：导入 SQLite
        import_snapshot_to_db()

        print(f"[{datetime.now()}] [OK] BNBU 数据更新完成")
    except Exception as e:
        print(f"[{datetime.now()}] [ERR] 更新失败: {e}")


# ---------------------------------------------------------------------------
# APScheduler 注册
# ---------------------------------------------------------------------------

scheduler = APScheduler()


def register_scheduler(app):
    """将 APScheduler 绑定到 Flask app 并注册每日 03:00 的定时任务。

    参数：
        app (Flask): 已配置好的 Flask 应用实例。

    注册的任务：
        - ID：bnbu_daily_update
        - 触发器：cron，每天 03:00 执行
        - 执行函数：run_crawler_and_import（爬虫→分析→入库）

    说明：
        SCHEDULER_API_ENABLED = True 会暴露 /scheduler/jobs 等调试端点，
        可在开发阶段用于确认任务注册状态；生产环境建议关闭或加权限保护。
        scheduler.start() 必须在 init_app() 之后调用，否则 Flask 上下文
        尚未就绪，任务内部若需访问 app.config 将会出错。
    """
    app.config['SCHEDULER_API_ENABLED'] = True
    scheduler.init_app(app)
    scheduler.add_job(
        id='bnbu_daily_update',
        func=run_crawler_and_import,
        trigger='cron',
        hour=3,
        minute=0,
    )
    scheduler.start()
    print("[OK] BNBU 定时任务已注册（每天 03:00）")


# ---------------------------------------------------------------------------
# 手动执行入口（用于首次部署或数据修复）
# ---------------------------------------------------------------------------

if __name__ == '__main__':
    init_bnbu_tables()
    import_snapshot_to_db()
