"""
BNBU 专项数据深度分析
输入：../02_data_bnbu/latest_snapshot.json + ../02_data_bnbu/danmaku/*.json
输出：../08_static_result/bnbu/*.csv

本脚本针对北师港大（BNBU）相关 B 站视频进行专项分析，涵盖：
  - 视频概况统计
  - 热门视频 / UP 主排行
  - 分区分布与时间趋势
  - 弹幕词频词云
  - 弹幕密度高燃时刻识别
"""

import json
import re
from pathlib import Path
from collections import Counter
from datetime import datetime

import pandas as pd
import jieba


# ─── 路径常量 ────────────────────────────────────────────────────────────────
INPUT_SNAPSHOT = Path('../02_data_bnbu/latest_snapshot.json')
INPUT_DANMAKU_DIR = Path('../02_data_bnbu/danmaku')
OUTPUT_DIR = Path('../08_static_result/bnbu')
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
STOPWORDS_FILE = Path('../02_preprocess/chineseStopWords.txt')


# ─── 数据加载 ─────────────────────────────────────────────────────────────────

def load_videos() -> pd.DataFrame:
    """
    从 latest_snapshot.json 加载视频快照，返回结构化 DataFrame。

    业务问题
    --------
    快照文件由 bnbu_video_crawler.py 生成，每次爬取后覆盖写入，
    包含本次采集的所有 BNBU 相关视频元数据。

    技术要点
    --------
    - pubdate 字段在 JSON 中以 Unix 时间戳（整数秒）或 ISO 字符串两种
      格式混杂存在，使用 ``errors='coerce'`` 可将无法解析的值静默转为 NaT，
      避免整批数据因个别脏数据而失败。
    - 返回的 DataFrame 中 pubdate 列为 pandas Timestamp 类型，
      便于后续按月/按年聚合和时序分析。

    Returns
    -------
    pd.DataFrame
        每行对应一个视频，列包含 bvid / title / up_name / view / like /
        coin / favorite / pubdate / tname / source_keyword 等。
    """
    with open(INPUT_SNAPSHOT, encoding='utf-8') as f:
        videos = json.load(f)
    df = pd.DataFrame(videos)
    df['pubdate'] = pd.to_datetime(df['pubdate'], errors='coerce')
    return df


# ─── 分析函数 ─────────────────────────────────────────────────────────────────

def overview_stats(df: pd.DataFrame):
    """
    输出视频数据集的全局概况指标，写入 overview.csv。

    业务问题
    --------
    在开展细粒度分析之前，先对数据集的规模、来源构成和核心互动量级
    有一个宏观认知，为后续分析提供基准参考（如"平均播放量多少算高"）。

    技术要点
    --------
    - ``source_keyword`` 字段由爬虫注入，格式为：
        * 关键词搜索来源：直接存储搜索词（如 "北师港大"）
        * 官方号来源：以 "official:" 前缀标识（如 "official:123456"）
      通过 ``str.startswith('official:')`` 区分两类来源，统计各自占比，
      便于评估"搜索覆盖 vs 官方发布"的数据构成。
    - 结果以转置形式（指标名为行索引，value 为列）写出，方便人工阅读
      并与 Excel / Google Sheets 的垂直表格习惯一致。
    - 编码使用 utf-8-sig（BOM 头），保证 Windows Excel 直接打开不乱码。

    Parameters
    ----------
    df : pd.DataFrame
        由 load_videos() 返回的视频 DataFrame。
    """
    stats = {
        '视频总数': len(df),
        '不重复 UP 主数': df['up_name'].nunique(),
        '总播放量': int(df['view'].sum()),
        '总点赞': int(df['like'].sum()),
        '总投币': int(df['coin'].sum()),
        '总收藏': int(df['favorite'].sum()),
        '平均播放量': round(df['view'].mean(), 2),
        '中位数播放量': int(df['view'].median()),
        '最早发布': str(df['pubdate'].min()),
        '最新发布': str(df['pubdate'].max()),
        '来源_搜索关键词': int((~df['source_keyword'].str.startswith('official:')).sum()),
        '来源_官方号': int(df['source_keyword'].str.startswith('official:').sum()),
    }
    pd.DataFrame([stats]).T.to_csv(
        OUTPUT_DIR / 'overview.csv',
        header=['value'], encoding='utf-8-sig'
    )
    print("✓ overview.csv")


def top_videos(df: pd.DataFrame):
    """
    筛选播放量 Top 20 视频，写入 top_videos.csv。

    业务问题
    --------
    识别 BNBU 相关内容中传播效果最好的视频，为后续内容策略分析、
    标题关键词提取和弹幕高燃时刻定位提供重点研究样本。

    技术要点
    --------
    - 使用 ``DataFrame.nlargest(n, col)`` 而非先排序再切片，
      nlargest 内部基于堆结构实现，在大数据集上效率更高（O(n log k) vs O(n log n)）。
    - 保留 source_keyword 列以便区分该视频是通过搜索还是官方号爬取的，
      为数据来源溯源提供依据。

    Parameters
    ----------
    df : pd.DataFrame
        由 load_videos() 返回的视频 DataFrame。
    """
    cols = ['bvid', 'title', 'up_name', 'view', 'like', 'coin', 'favorite', 'pubdate', 'source_keyword']
    df.nlargest(20, 'view')[cols].to_csv(
        OUTPUT_DIR / 'top_videos.csv', index=False, encoding='utf-8-sig'
    )
    print("✓ top_videos.csv")


def top_ups(df: pd.DataFrame):
    """
    统计 UP 主维度的视频数、总播放量、总点赞和平均播放量，写入 top_ups.csv。

    业务问题
    --------
    识别在 BNBU 相关内容领域持续输出且影响力最大的创作者，
    帮助判断该话题的内容生产是否高度集中（头部效应）还是相对分散。

    技术要点
    --------
    - ``groupby + agg`` 字典语法（NamedAgg 风格）在 pandas >= 0.25 中
      可直接为聚合结果列命名，避免后续再次 rename，代码更简洁。
    - ``avg_view`` 使用 mean 而非 sum/count，可反映单个 UP 主的"单视频平均
      影响力"，与总播放量配合使用，能区分"高产但低热"和"低产但爆款"两类创作者。
    - 取 Top 20 时按 total_view 降序，而非 video_count，
      保证排行榜代表的是影响力而非发布频率。

    Parameters
    ----------
    df : pd.DataFrame
        由 load_videos() 返回的视频 DataFrame。
    """
    up_stats = df.groupby('up_name').agg(
        video_count=('bvid', 'count'),
        total_view=('view', 'sum'),
        total_like=('like', 'sum'),
        avg_view=('view', 'mean'),
    ).reset_index()
    up_stats.sort_values('total_view', ascending=False).head(20).to_csv(
        OUTPUT_DIR / 'top_ups.csv', index=False, encoding='utf-8-sig'
    )
    print("✓ top_ups.csv")


def category_distribution(df: pd.DataFrame):
    """
    统计视频在 B 站一级分区（tname）的分布，写入 category_distribution.csv。

    业务问题
    --------
    了解 BNBU 相关内容集中在哪些分区（如"校园学习"、"生活"、"游戏"），
    有助于判断该话题的内容类型构成，为平台运营和内容推荐策略分析提供依据。

    技术要点
    --------
    - ``value_counts()`` 默认按频次降序排列，无需额外 sort_values。
    - 增加 ratio 列（百分比）方便可视化时直接使用，避免在 ECharts 层面
      重复计算归一化，也便于人工读取理解占比关系。

    Parameters
    ----------
    df : pd.DataFrame
        由 load_videos() 返回的视频 DataFrame。
    """
    cat = df['tname'].value_counts().reset_index()
    cat.columns = ['tname', 'count']
    cat['ratio'] = (cat['count'] / cat['count'].sum() * 100).round(2)
    cat.to_csv(OUTPUT_DIR / 'category_distribution.csv', index=False, encoding='utf-8-sig')
    print("✓ category_distribution.csv")


def time_distribution(df: pd.DataFrame):
    """
    按自然月统计视频发布数量、总播放量和平均播放量，写入 time_distribution.csv。

    业务问题
    --------
    揭示 BNBU 相关视频的发布时间规律（如是否在招生季、重大活动前后出现峰值），
    同时观察各月内容的平均质量（avg_view）是否随时间趋势变化。

    技术要点
    --------
    - ``dt.to_period('M')`` 将 Timestamp 转为 pandas Period 对象，
      再 ``.astype(str)`` 得到 "YYYY-MM" 格式字符串，方便 ECharts 时间轴直接消费。
    - 先 ``dropna(subset=['pubdate'])`` 剔除发布时间缺失的记录，
      防止 NaT 值被错误地分组到某一时间桶，污染时间趋势。
    - ``df2 = df.dropna(...).copy()`` 使用显式 copy() 避免 pandas SettingWithCopyWarning，
      因为后续要在切片上新增 year_month 列。

    Parameters
    ----------
    df : pd.DataFrame
        由 load_videos() 返回的视频 DataFrame。
    """
    df2 = df.dropna(subset=['pubdate']).copy()
    df2['year_month'] = df2['pubdate'].dt.to_period('M').astype(str)
    monthly = df2.groupby('year_month').agg(
        count=('bvid', 'count'),
        total_view=('view', 'sum'),
        avg_view=('view', 'mean'),
    ).reset_index()
    monthly.to_csv(OUTPUT_DIR / 'time_distribution.csv', index=False, encoding='utf-8-sig')
    print("✓ time_distribution.csv")


def load_stopwords() -> set:
    """
    加载通用中文停用词表，并追加弹幕场景专用停用词，返回停用词集合。

    业务问题
    --------
    弹幕文本高度口语化，充斥大量情感语气词（"哈哈"、"666"）和梗词，
    若不过滤，这类无语义信息的词会主导词云，掩盖真正有价值的讨论内容。

    技术要点
    --------
    **为什么把 BNBU / UIC 本身加入停用词？**
      由于本数据集本身就是以 BNBU 为关键词筛选的，"BNBU""UIC" 在几乎
      所有弹幕相关视频中都会高频出现，若保留，它们将强势占据词云前两位，
      反而对"BNBU 视频里大家在讨论什么"这个核心问题毫无增量信息。
      将其加入停用词，可让词云聚焦于话题内部的差异化讨论（如专业名称、
      活动名、情感评价词），提升分析价值。

    **笑声/弹幕梗的处理**
      "哈哈"系列和"233"系列是 B 站弹幕的语用性互动词，仅代表"观众在笑"
      这一元信息，而非对视频内容的实质性描述，与停用词的过滤原则一致。

    Returns
    -------
    set
        包含所有停用词的集合，供 jieba 分词后的过滤步骤使用。
    """
    stopwords = set()
    if STOPWORDS_FILE.exists():
        with open(STOPWORDS_FILE, encoding='utf-8') as f:
            stopwords = {line.strip() for line in f if line.strip()}

    # 弹幕场景专用停用词
    stopwords.update([
        # 笑声系：纯情绪互动，无内容信息
        '哈哈', '哈哈哈', '哈哈哈哈', '哈哈哈哈哈',
        # 弹幕梗：数字符号类语气词
        '233', '2333', '23333', '666', '6666',
        # 品牌词自身：避免占据词云主视觉，屏蔽后词云才能反映内部讨论焦点
        'BNBU', 'UIC',
        # 高频虚词：jieba 对口语短句分词后的常见噪声词
        '没', '都', '真', '好', '说', '看', '来', '去', '还', '又',
    ])
    return stopwords


def danmaku_wordcloud(df: pd.DataFrame):
    """
    对所有视频的弹幕文本进行 jieba 分词，统计词频 Top 200，写入 danmaku_wordcloud.csv。

    业务问题
    --------
    通过词频分布揭示受众在 BNBU 相关视频下的讨论焦点：
    是在讨论课程内容、校园生活，还是招生问题、情感话题？
    词云是探索性数据分析（EDA）阶段快速感知受众舆情的有效工具。

    技术要点
    --------
    - 遍历所有 bvid 对应的弹幕 JSON 文件，若文件不存在则跳过（增量容错），
      不因部分视频弹幕未爬取而中断整个分析。
    - jieba.cut() 使用精确模式（默认），对口语化弹幕短句效果优于全模式，
      不会过度切分。
    - 双重过滤条件：
        1. ``len(word) >= 2``：过滤单字词（停用词表无法穷举所有单字虚词）
        2. ``not re.fullmatch(r'[a-zA-Z0-9]+', word)``：过滤纯英文/数字串
           （如弹幕中的时间戳格式 "1:30"、链接碎片等），保留中文主体内容。
    - 使用 ``collections.Counter`` 而非 dict 手动计数，Counter.most_common(n)
      内部使用 heapq.nlargest，时间复杂度 O(n log k)，适合大词频场景。

    Parameters
    ----------
    df : pd.DataFrame
        由 load_videos() 返回的视频 DataFrame，用于枚举 bvid。
    """
    stopwords = load_stopwords()
    word_counter = Counter()
    total_danmaku = 0

    for bvid in df['bvid']:
        dm_file = INPUT_DANMAKU_DIR / f"{bvid}.json"
        if not dm_file.exists():
            continue
        with open(dm_file, encoding='utf-8') as f:
            dm_data = json.load(f)
        for dm in dm_data.get('danmakus', []):
            content = dm.get('content', '').strip()
            if not content:
                continue
            total_danmaku += 1
            for word in jieba.cut(content):
                word = word.strip()
                # 只保留长度 >=2 且非纯英数的词
                if len(word) >= 2 and word not in stopwords:
                    if not re.fullmatch(r'[a-zA-Z0-9]+', word):
                        word_counter[word] += 1

    pd.DataFrame(word_counter.most_common(200), columns=['word', 'count']).to_csv(
        OUTPUT_DIR / 'danmaku_wordcloud.csv', index=False, encoding='utf-8-sig'
    )
    print(f"✓ danmaku_wordcloud.csv（共 {total_danmaku} 条弹幕）")


def hot_danmaku_moments(df: pd.DataFrame):
    """
    识别每个视频的弹幕密度高峰时刻（高燃时刻），写入 hot_moments.csv。

    业务问题
    --------
    B 站弹幕具有时间戳，当弹幕在某一时段集中爆发，通常对应视频中
    让观众产生强烈情绪共鸣的片段（如精彩镜头、搞笑桥段、感人时刻）。
    识别这些"高燃时刻"有助于：
      - 定位视频的核心高光片段，辅助内容运营剪辑；
      - 作为"用户参与度"的代理指标，补充仅靠总弹幕数无法体现的
        时序集中度信息。

    技术要点（弹幕密度聚类的简化版）
    --------------------------------
    **算法原理**
    正式的弹幕密度聚类会将弹幕时间序列视为一维点集，
    使用 DBSCAN 或 KDE（核密度估计）找到密度极值点。
    本函数采用"等宽时间窗口计数"作为简化替代：
      1. 将视频时间轴按 ``window_size`` 秒均匀分桶（bucket = time // window_size）；
      2. 统计每桶内的弹幕数量；
      3. 取每个视频弹幕数最多的 Top 3 桶作为高燃候选，
         并过滤掉弹幕数 < 5 的稀疏桶（噪声阈值）。

    **10 秒窗口的选择依据**
      - 窗口太短（如 1~3 秒）：单条弹幕的随机性会造成大量噪声峰，
        难以区分"真实高燃"与"偶发单条"；
      - 窗口太长（如 30~60 秒）：分辨率过粗，不同情绪段被合并，
        定位精度不足以指导视频剪辑；
      - 10 秒是 B 站弹幕分析领域常见的经验窗口，兼顾平滑性和粒度，
        与人类感知的"一个短镜头"时长吻合。

    **与正式聚类的差异**
      简化版不考虑桶与桶之间的连续性（相邻桶合并），也不支持
      可变带宽。若需更精确的高燃时刻定位，可将本函数的输出
      作为 DBSCAN 的初始候选集，进一步细化。

    Parameters
    ----------
    df : pd.DataFrame
        由 load_videos() 返回的视频 DataFrame，用于枚举 bvid。
    """
    results = []
    for bvid in df['bvid']:
        dm_file = INPUT_DANMAKU_DIR / f"{bvid}.json"
        if not dm_file.exists():
            continue
        with open(dm_file, encoding='utf-8') as f:
            dm_data = json.load(f)
        dm_list = dm_data.get('danmakus', [])
        # 弹幕太少的视频（< 20 条）跳过，统计意义不大
        if len(dm_list) < 20:
            continue

        window_size = 10  # 秒；兼顾平滑性与粒度的经验值，见 docstring 说明
        buckets = Counter()
        bucket_samples: dict[int, list] = {}

        for dm in dm_list:
            t = dm.get('time_in_video', 0)
            bucket = int(t // window_size)
            buckets[bucket] += 1
            if bucket not in bucket_samples:
                bucket_samples[bucket] = []
            # 每桶最多保留 3 条示例弹幕，避免内存无限增长
            if len(bucket_samples[bucket]) < 3:
                bucket_samples[bucket].append(dm.get('content', ''))

        for bucket, count in buckets.most_common(3):
            if count < 5:  # 过滤噪声桶：弹幕数不足 5 条不算高燃
                continue
            time_start = bucket * window_size
            results.append({
                'bvid': bvid,
                'title': dm_data.get('title', ''),
                'time_start_sec': time_start,
                'time_display': f"{time_start // 60:02d}:{time_start % 60:02d}",
                'danmaku_count': count,
                'sample_danmakus': ' | '.join(bucket_samples[bucket]),
            })

    if results:
        pd.DataFrame(results).sort_values('danmaku_count', ascending=False).head(50).to_csv(
            OUTPUT_DIR / 'hot_moments.csv', index=False, encoding='utf-8-sig'
        )
        print(f"✓ hot_moments.csv（共 {len(results)} 个高燃时刻）")
    else:
        print("⚠️ 没有找到高燃时刻（可能弹幕数据不足）")


# ─── 主入口 ───────────────────────────────────────────────────────────────────

def main():
    """
    顺序执行全部分析模块，打印进度后退出。

    执行顺序
    --------
    1. load_videos()        —— 加载视频快照（I/O）
    2. overview_stats()     —— 全局概况
    3. top_videos()         —— 热门视频 Top 20
    4. top_ups()            —— UP 主排行 Top 20
    5. category_distribution() —— 分区分布
    6. time_distribution()  —— 月度时序
    7. danmaku_wordcloud()  —— 弹幕词频（I/O 密集，耗时最长）
    8. hot_danmaku_moments() —— 高燃时刻识别
    """
    df = load_videos()
    print(f"加载 {len(df)} 个视频")
    overview_stats(df)
    top_videos(df)
    top_ups(df)
    category_distribution(df)
    time_distribution(df)
    danmaku_wordcloud(df)
    hot_danmaku_moments(df)
    print("\n✅ 所有分析完成，结果在", OUTPUT_DIR)


if __name__ == '__main__':
    main()
