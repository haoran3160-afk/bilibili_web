"""BNBU 专区 Flask Blueprint"""

import sqlite3
from pathlib import Path
from flask import Blueprint, render_template, jsonify, request
from datetime import datetime

bnbu_bp = Blueprint('bnbu', __name__, url_prefix='')

DB_PATH = Path(__file__).parent / 'bilibili.db'


def get_db():
    """
    获取 SQLite 数据库连接。

    返回：
        sqlite3.Connection：已配置 row_factory=sqlite3.Row 的连接对象，
        支持通过列名访问查询结果字段。
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# ========== 页面路由 ==========

@bnbu_bp.route('/bnbu')
def bnbu_dashboard():
    """
    渲染 BNBU 专区仪表盘页面。

    路由：GET /bnbu
    返回：
        渲染后的 bnbu.html 模板，作为 BNBU 数据分析主界面入口。
    """
    return render_template('bnbu.html')


# ========== API 路由 ==========

@bnbu_bp.route('/api/bnbu/overview')
def api_overview():
    """
    获取 BNBU 视频数据总体概况。

    路由：GET /api/bnbu/overview
    无请求参数。

    返回（JSON）：
        {
            "video_count"    : int,   # 视频总数
            "up_count"       : int,   # 参与 UP 主数量
            "total_view"     : int,   # 累计播放量
            "total_like"     : int,   # 累计点赞数
            "total_coin"     : int,   # 累计投币数
            "total_favorite" : int,   # 累计收藏数
            "avg_view"       : float, # 平均播放量
            "median_view"    : int,   # 中位数播放量
            "latest_updated" : str,   # 最近一次数据更新时间
            "first_pubdate"  : str,   # 最早发布日期
            "last_pubdate"   : str    # 最新发布日期
        }

    用途：
        为仪表盘顶部 KPI 卡片提供汇总数据，一次请求获取全部关键指标。
        中位数通过 OFFSET 子查询单独计算，以避免 SQLite 不支持 MEDIAN() 的问题。
    """
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT 
            COUNT(*) AS video_count,
            COUNT(DISTINCT up_name) AS up_count,
            SUM(view) AS total_view,
            SUM(likes) AS total_like,
            SUM(coin) AS total_coin,
            SUM(favorite) AS total_favorite,
            AVG(view) AS avg_view,
            MAX(last_updated) AS latest_updated,
            MIN(pubdate) AS first_pubdate,
            MAX(pubdate) AS last_pubdate
        FROM bnbu_videos
    """)
    result = dict(cur.fetchone() or {})

    # 中位数单独查（SQLite 无原生 MEDIAN，用 OFFSET 近似）
    cur.execute("""
        SELECT view FROM bnbu_videos ORDER BY view LIMIT 1 
        OFFSET (SELECT COUNT(*)/2 FROM bnbu_videos)
    """)
    r = cur.fetchone()
    result['median_view'] = r['view'] if r else 0

    conn.close()
    return jsonify(result)


@bnbu_bp.route('/api/bnbu/top_videos')
def api_top_videos():
    """
    获取播放/互动量最高的 BNBU 视频列表（Top N）。

    路由：GET /api/bnbu/top_videos

    请求参数（Query String）：
        n       (int, 可选, 默认 20, 上限 100)：返回视频数量。
        sort_by (str, 可选, 默认 'view')：排序字段，
                 允许值：view | likes | coin | favorite | share。
                 其他值将被忽略并回退为 'view'。

    返回（JSON）：
        {
            "sort_by": str,   # 实际使用的排序字段
            "items": [
                {
                    "bvid"           : str,
                    "title"          : str,
                    "up_name"        : str,
                    "view"           : int,
                    "likes"          : int,
                    "coin"           : int,
                    "favorite"       : int,
                    "share"          : int,
                    "pubdate"        : str,
                    "pic"            : str,  # 封面图 URL
                    "tname"          : str,  # 分区名
                    "source_keyword" : str   # 采集关键词
                },
                ...
            ]
        }

    用途：
        为热门视频排行榜卡片和可排序表格提供数据，
        支持前端按不同互动维度动态切换排序。

    安全说明：
        sort_by 通过白名单集合过滤，确保只有预定义字段名可进入 SQL，
        防止用户通过构造恶意字段名发动 SQL 注入攻击。
    """
    n = min(int(request.args.get('n', 20)), 100)
    sort_by = request.args.get('sort_by', 'view')

    # 白名单过滤：这里用白名单过滤而不是直接拼接用户输入，避免 SQL 注入。
    # sort_by 仅允许为以下固定字段名之一；任何不在列表中的值均回退为 'view'。
    ALLOWED_SORT_FIELDS = ('view', 'likes', 'coin', 'favorite', 'share')
    if sort_by not in ALLOWED_SORT_FIELDS:
        sort_by = 'view'

    conn = get_db()
    cur = conn.cursor()
    # sort_by 已经过白名单校验，此处 f-string 拼接是安全的，
    # 不存在用户可控的任意字符串注入风险。
    cur.execute(f"""
        SELECT bvid, title, up_name, view, likes, coin, favorite, 
               share, pubdate, pic, tname, source_keyword
        FROM bnbu_videos
        ORDER BY {sort_by} DESC
        LIMIT ?
    """, (n,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return jsonify({'items': rows, 'sort_by': sort_by})


@bnbu_bp.route('/api/bnbu/top_ups')
def api_top_ups():
    """
    获取 BNBU 视频中 UP 主的综合排行。

    路由：GET /api/bnbu/top_ups

    请求参数（Query String）：
        n (int, 可选, 默认 15, 上限 50)：返回 UP 主数量。

    返回（JSON）：
        {
            "items": [
                {
                    "up_name"     : str,   # UP 主昵称
                    "video_count" : int,   # 发布 BNBU 相关视频数
                    "total_view"  : int,   # 累计播放量
                    "total_like"  : int,   # 累计点赞数
                    "avg_view"    : float  # 平均单视频播放量
                },
                ...
            ]
        }

    用途：
        为 UP 主贡献度排行榜提供聚合数据，
        帮助发现在 BNBU 内容生态中最活跃、影响力最大的创作者。
    """
    n = min(int(request.args.get('n', 15)), 50)
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT up_name, 
               COUNT(*) AS video_count,
               SUM(view) AS total_view,
               SUM(likes) AS total_like,
               AVG(view) AS avg_view
        FROM bnbu_videos
        GROUP BY up_name
        ORDER BY total_view DESC
        LIMIT ?
    """, (n,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return jsonify({'items': rows})


@bnbu_bp.route('/api/bnbu/wordcloud')
def api_wordcloud():
    """
    获取弹幕词云所需的高频词汇数据。

    路由：GET /api/bnbu/wordcloud

    请求参数（Query String）：
        n (int, 可选, 默认 100, 上限 500)：返回词条数量，
          取频次最高的前 n 个词。

    返回（JSON）：
        {
            "words": [
                {
                    "name"  : str, # 词语
                    "value" : int  # 出现次数（用于词云权重）
                },
                ...
            ],
            "source": str  # 数据来源："danmaku" 或 "title"（降级）
        }

    用途：
        为前端 ECharts WordCloud 组件提供标准格式数据（name/value 结构）。
        若弹幕词频表为空（尚未爬取弹幕），自动降级从视频标题中提取关键词
        作为备用词云数据，确保页面始终有内容展示。
    """
    import re
    from collections import Counter

    n = min(int(request.args.get('n', 100)), 500)
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT word, count FROM bnbu_danmaku_words ORDER BY count DESC LIMIT ?",
        (n,)
    )
    rows = [{'name': r['word'], 'value': r['count']} for r in cur.fetchall()]

    if not rows:
        # 降级：从视频标题提取词语（简单分词：按常见标点符号切割）
        cur.execute("SELECT title FROM bnbu_videos WHERE title IS NOT NULL AND title != ''")
        titles = [r['title'] for r in cur.fetchall()]
        word_counter: Counter = Counter()
        STOPWORDS = {
            'BNBU', 'BNU', 'bnbu', '北师港浸大', '北师大', '港浸大',
            '的', '了', '在', '是', '我', '有', '和', '就', '不', '人',
            '都', '一', '一个', '上', '也', '很', '到', '说', '要',
            '去', '你', '会', '着', '没有', '看', '好', '自己', '这',
            'the', 'a', 'an', 'of', 'to', 'in', 'for', 'is', 'and',
        }
        for title in titles:
            # 按非汉字/非字母数字切割
            tokens = re.split(r'[^\w\u4e00-\u9fff]+', title)
            for tok in tokens:
                tok = tok.strip()
                if len(tok) >= 2 and tok not in STOPWORDS:
                    word_counter[tok] += 1
        rows = [
            {'name': w, 'value': c}
            for w, c in word_counter.most_common(n)
            if c >= 1
        ]
        conn.close()
        return jsonify({'words': rows, 'source': 'title'})

    conn.close()
    return jsonify({'words': rows, 'source': 'danmaku'})


@bnbu_bp.route('/api/bnbu/categories')
def api_categories():
    """
    获取 BNBU 视频的 Bilibili 分区分布数据。

    路由：GET /api/bnbu/categories
    无请求参数。

    返回（JSON）：
        {
            "items": [
                {
                    "name"  : str, # 分区名称（tname 或 source_keyword 降级）
                    "value" : int  # 该分区视频数量
                },
                ...
            ]
        }

    用途：
        为饼图 / 环形图提供分区占比数据。
        当 tname 字段为空时，自动降级使用 source_keyword 作为分组依据，
        确保页面始终有数据可展示。
    """
    conn = get_db()
    cur = conn.cursor()

    # 优先使用 tname 非空的记录
    cur.execute("""
        SELECT tname AS name, COUNT(*) AS value
        FROM bnbu_videos
        WHERE tname IS NOT NULL AND tname != ''
        GROUP BY tname
        ORDER BY value DESC
    """)
    rows = [dict(r) for r in cur.fetchall()]

    # 如果 tname 全部为空，降级使用 source_keyword 作为分类
    if not rows:
        cur.execute("""
            SELECT COALESCE(NULLIF(source_keyword, ''), '未知关键词') AS name,
                   COUNT(*) AS value
            FROM bnbu_videos
            GROUP BY name
            ORDER BY value DESC
        """)
        rows = [dict(r) for r in cur.fetchall()]

    conn.close()
    return jsonify({'items': rows})


@bnbu_bp.route('/api/bnbu/time_distribution')
def api_time_distribution():
    """
    获取 BNBU 视频按月聚合的发布时间分布。

    路由：GET /api/bnbu/time_distribution
    无请求参数。

    返回（JSON）：
        {
            "items": [
                {
                    "month"      : str, # 年月，格式 YYYY-MM（如 "2023-09"）
                    "count"      : int, # 当月发布视频数
                    "total_view" : int  # 当月视频累计播放量
                },
                ...
            ]
        }

    用途：
        为时序折线图 / 柱状图提供按月粒度的历史发布趋势数据，
        可用于分析 BNBU 内容创作热度的季节性规律及关键时间节点。
        通过 substr(pubdate, 1, 7) 提取年月，过滤空值后按时间升序排列。
    """
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT substr(pubdate, 1, 7) AS month,
               COUNT(*) AS count,
               SUM(view) AS total_view
        FROM bnbu_videos
        WHERE pubdate IS NOT NULL AND pubdate != ''
        GROUP BY substr(pubdate, 1, 7)
        ORDER BY month
    """)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return jsonify({'items': rows})


@bnbu_bp.route('/api/bnbu/trend/<bvid>')
def api_trend(bvid: str):
    """
    获取单个视频的多日播放量增长曲线（快照历史）。

    路由：GET /api/bnbu/trend/<bvid>

    路径参数：
        bvid (str)：Bilibili 视频唯一标识符（如 "BV1xx411c7mD"）。

    返回（JSON）：
        {
            "bvid": str,       # 请求的视频 bvid
            "history": [
                {
                    "snapshot_date" : str, # 快照日期，格式 YYYY-MM-DD
                    "view"          : int, # 当日播放量快照值
                    "likes"         : int, # 当日点赞数快照值
                    "coin"          : int, # 当日投币数快照值
                    "favorite"      : int  # 当日收藏数快照值
                },
                ...
            ]
        }

    用途：
        为视频详情页的增长趋势折线图提供时序数据，
        展示视频发布后各项互动指标随时间的变化轨迹，
        数据来源为每日定时爬取写入的 bnbu_snapshots 快照表。
        若该 bvid 尚无快照记录，history 返回空列表。
    """
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT snapshot_date, view, likes, coin, favorite 
        FROM bnbu_snapshots 
        WHERE bvid = ? 
        ORDER BY snapshot_date
    """, (bvid,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return jsonify({'bvid': bvid, 'history': rows})


@bnbu_bp.route('/api/bnbu/refresh', methods=['POST'])
def api_refresh():
    """
    手动触发一次 BNBU 数据爬取与导入任务（演示用途）。

    路由：POST /api/bnbu/refresh
    无请求参数，无请求体。

    返回（JSON）：
        {
            "status"  : "started",       # 任务已提交状态标识
            "message" : str              # 提示用户等待时长的说明文字
        }

    用途：
        通过 APScheduler 的 date trigger 立即将 run_crawler_and_import
        以一次性任务的形式加入调度队列，无需等待下一次定时触发，
        适用于演示场景或数据临时刷新需求。
        实际爬取与入库约需 5–15 分钟，请求返回后异步执行，
        前端应提示用户稍后手动刷新页面查看最新数据。

    注意：
        生产环境建议增加权限校验（如 token / session）防止接口被滥用。
    """
    from scheduler import scheduler, run_crawler_and_import
    scheduler.add_job(
        id=f'manual_refresh_{datetime.now().timestamp()}',
        func=run_crawler_and_import,
        trigger='date',  # date trigger：加入队列后立即执行一次
    )
    return jsonify({'status': 'started', 'message': '爬取任务已启动，5-15 分钟后刷新查看'})
