"""bnbu_video_crawler.py — BNBU 相关视频基础信息爬虫

功能概述
--------
1. 按 config.SEARCH_KEYWORDS 逐关键词调用 B 站搜索接口，收集命中视频列表。
2. 按 config.OFFICIAL_UIDS 抓取官方/半官方账号的全部（或上限条数）投稿。
3. 以 bvid 为主键对上述两步结果去重，再逐条调用 view 接口补全互动数据与 cid。
4. 将最终结果写入 02_data_bnbu/videos_YYYYMMDD.json 及 latest_snapshot.json。

设计要点说明
------------
① 为什么搜索/投稿接口需要 WBI 签名，而 view 接口不需要？
    B 站于 2023 年底对多数"列表类"接口（搜索、UP 主稿件列表等）启用了
    WBI（Web-Based Interface）签名校验——请求缺少合法的 w_rid/wts 参数时
    会返回 -412（风控拦截）。
    view 接口（/x/web-interface/view）目前仍属于"公开只读"接口，
    仅凭合法 User-Agent + Referer 即可访问，无需额外签名。
    这一区分是 B 站按接口风险级别逐步收紧的结果，未来可能改变。

② 为什么按 bvid 去重？
    同一个视频可能被多个关键词命中，也可能同时出现在搜索结果和 UP 主投稿列表中。
    bvid（BV 号）是 B 站视频的全局唯一标识，用它做 dict key 天然去重，
    既保证不重复调用 view 接口（节省请求配额），也避免数据集中出现重复行。

③ 为什么分两步——先爬列表，再补全详情？
    搜索接口与投稿列表接口返回的是"摘要数据"：
      - 缺少 like / coin / favorite / share / reply（重要互动指标）
      - 缺少 cid（分 P 的 CID，后续爬弹幕必需）
      - pubdate 精度不足或格式不统一
    如果在列表阶段就逐条调用 view 接口，会与翻页逻辑交织在一起，
    难以控制整体速率且失败处理复杂。
    分两步的好处：
      - 先快速拿到所有 bvid 列表（速度快，失败可重试整页）
      - 再统一、可控地补全每条视频的详情（失败只影响单条，不中断整体）
"""

import json
import os
import random
import re
import time
from datetime import datetime
from pathlib import Path

from tqdm import tqdm

import config
from wbi_sign import WbiSigner


# ─────────────────────────────────────────────────────────────────────────────
# 搜索模块
# ─────────────────────────────────────────────────────────────────────────────

def search_by_keyword(signer: WbiSigner, keyword: str, max_pages: int) -> list[dict]:
    """用关键词在 B 站搜索视频，返回摘要信息列表。

    调用接口：GET /x/web-interface/wbi/search/type
    需要 WBI 签名（原因见模块顶部说明①）。

    Args:
        signer:    WbiSigner 实例，负责计算 w_rid/wts 并附带 session cookie。
        keyword:   搜索关键词，如 "BNBU"、"北师港浸大" 等。
        max_pages: 最多翻多少页搜索结果，由 config.MAX_PAGES_PER_KEYWORD 控制。

    Returns:
        list[dict]：每个 dict 包含视频摘要字段，尚未包含 cid/like/coin 等详情。
        字段含义见 enrich_video_detail() 的补全逻辑。
    """
    results = []

    for page in range(1, max_pages + 1):
        # 旧版搜索端点（无 wbi/ 前缀）对未登录用户不返回 v_voucher 拦截
        url = 'https://api.bilibili.com/x/web-interface/search/type'
        params = {
            'search_type': 'video',
            'keyword': keyword,
            'page': page,
            'page_size': 20,
        }

        # 旧端点无需 WBI 签名，直接用 session.get 即可
        resp = signer.session.get(url, params=params, timeout=15)
        data = resp.json()

        if data.get('code') != 0:
            print(f"[WARN] 搜索 '{keyword}' 第 {page} 页失败: "
                  f"code={data.get('code')} msg={data.get('message')}")
            if data.get('code') == -412:
                # -412 表示触发风控，需要长时间冷却后才能继续
                print("[WARN] 触发 -412 风控，等待 60 秒...")
                time.sleep(60)
            break  # 任何错误都停止继续翻页，避免无效请求积累

        # 搜索结果位于 data.data.result
        items = data.get('data', {}).get('result', []) or []
        if not items:
            break  # 结果为空说明已经超出真实页数，提前退出

        for item in items:
            # B 站搜索接口在 title 里嵌入 <em class="keyword">…</em> 高亮标签，
            # 必须用正则剥离，否则存入数据库后会污染文本字段
            clean_title = re.sub(r'<[^>]+>', '', item.get('title', ''))

            # 搜索结果中图片 URL 有时以 "//" 开头（省略了协议），补全为 https
            pic_url = item.get('pic', '')
            if pic_url.startswith('//'):
                pic_url = 'https:' + pic_url

            results.append({
                'bvid': item['bvid'],
                'aid': item['aid'],
                'title': clean_title,
                'up_name': item.get('author', ''),
                'up_mid': item.get('mid', 0),
                'pic': pic_url,
                'description': item.get('description', ''),
                'view': item.get('play', 0),        # 搜索接口中播放量字段名为 play
                'danmaku': item.get('video_review', 0),  # 弹幕数字段名为 video_review
                'duration_str': item.get('duration', ''),  # 格式为 "mm:ss"，详情阶段再换算
                'tname': item.get('typename', ''),  # 视频分区名
                'source_keyword': keyword,           # 记录命中来源，便于后续溯源分析
            })

        # 翻页前随机等待，模拟人工浏览节奏，降低触发风控概率
        time.sleep(random.uniform(
            config.REQUEST_INTERVAL_MIN,
            config.REQUEST_INTERVAL_MAX,
        ))

    return results


# ─────────────────────────────────────────────────────────────────────────────
# UP 主投稿模块
# ─────────────────────────────────────────────────────────────────────────────

def fetch_up_videos(signer: WbiSigner, mid: int, max_videos: int) -> list[dict]:
    """爬取指定 UP 主的投稿视频列表（按发布时间倒序）。

    调用接口：GET /x/space/wbi/arc/search
    需要 WBI 签名（原因见模块顶部说明①）。

    Args:
        signer:     WbiSigner 实例。
        mid:        UP 主的 B 站数字 UID。
        max_videos: 最多抓取多少条投稿，由 config.MAX_VIDEOS_PER_UP 控制。
                    实际抓到的条数可能少于此值（账号投稿总数不足时）。

    Returns:
        list[dict]：视频摘要列表，source_keyword 字段格式为 "official:{mid}"，
        用于在最终数据集中区分搜索来源与官方号来源。
    """
    results = []

    # 该接口每页最多 30 条，向上取整计算需要翻几页
    pages = (max_videos + 29) // 30

    for page in range(1, pages + 1):
        url = 'https://api.bilibili.com/x/space/wbi/arc/search'
        params = {
            'mid': mid,
            'pn': page,   # 页码（page number）
            'ps': 30,     # 每页条数（page size），最大 30
            'order': 'pubdate',  # 按发布时间倒序，确保拿到最新投稿
        }

        resp = signer.get(url, params, timeout=15)
        data = resp.json()

        if data.get('code') != 0:
            print(f"[WARN] 爬取 UP {mid} 第 {page} 页失败: "
                  f"code={data.get('code')} msg={data.get('message')}")
            break  # 接口报错时停止，不再继续翻页

        # 视频列表位于 data.data.list.vlist
        vlist = data.get('data', {}).get('list', {}).get('vlist', [])
        if not vlist:
            break  # 已无更多数据

        for v in vlist:
            pic = v['pic']
            if pic.startswith('//'):
                pic = 'https:' + pic  # 补全协议头

            results.append({
                'bvid': v['bvid'],
                'aid': v['aid'],
                'title': v['title'],
                'up_name': v['author'],
                'up_mid': v['mid'],
                'pic': pic,
                'description': v.get('description', ''),
                'view': v['play'],
                'danmaku': v.get('video_review', 0),
                'duration_str': v.get('length', ''),   # 格式同搜索结果 "mm:ss"
                'tname': v.get('typename', ''),
                # source_keyword 用 "official:{mid}" 前缀标记，
                # 与关键词搜索来源区分开（main() 中会用 startswith 判断）
                'source_keyword': f'official:{mid}',
            })

        time.sleep(random.uniform(
            config.REQUEST_INTERVAL_MIN,
            config.REQUEST_INTERVAL_MAX,
        ))

        # 已积累足够条数则提前退出，不必继续翻页
        if len(results) >= max_videos:
            break

    # 截断到上限，保证不超过 max_videos 条
    return results[:max_videos]


# ─────────────────────────────────────────────────────────────────────────────
# 详情补全模块
# ─────────────────────────────────────────────────────────────────────────────

def enrich_video_detail(signer: WbiSigner, video: dict) -> dict:
    """调用 view 接口，将互动统计数据与 cid 补全到视频 dict 中（原地修改）。

    调用接口：GET /x/web-interface/view
    此接口无需 WBI 签名（原因见模块顶部说明①）；
    但仍使用 signer.session，以复用同一个 requests.Session（带 Cookie、连接池）。

    搜索/投稿接口返回的摘要数据缺少以下字段，必须由本函数补全：
      - cid        分 P 的 Content ID，后续爬弹幕时必需
      - like / coin / favorite / share / reply  互动指标
      - pubdate    格式化后的发布日期字符串
      - duration   视频时长（秒数整数，比 duration_str 更易处理）

    失败处理策略：若接口返回非 0 code，打印警告并返回原始 video dict，
    保证单条失败不影响整批数据的后续保存（原因见模块顶部说明③）。

    Args:
        signer: WbiSigner 实例（仅用其 .session 属性发起请求）。
        video:  已包含 bvid 的视频摘要 dict，将被原地更新。

    Returns:
        更新后的同一个 dict 引用。
    """
    url = 'https://api.bilibili.com/x/web-interface/view'

    resp = signer.session.get(
        url,
        params={'bvid': video['bvid']},
        headers={
            # 模拟真实浏览器请求头，避免被 CDN 层过滤
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                          'AppleWebKit/537.36 (KHTML, like Gecko) '
                          'Chrome/120.0.0.0 Safari/537.36',
            'Referer': 'https://www.bilibili.com/',
        },
        timeout=15,
    )
    data = resp.json()

    if data.get('code') != 0:
        # 补全失败：打印警告，返回原始摘要数据，继续后续视频的处理
        print(f"[WARN] 获取视频详情失败 bvid={video['bvid']}: "
              f"code={data.get('code')} msg={data.get('message')}")
        return video

    d = data['data']
    stat = d.get('stat', {})

    # 将 Unix 时间戳转为可读日期字符串；若字段缺失则置空
    pub_ts = d.get('pubdate', 0)
    pubdate_str = (
        datetime.fromtimestamp(pub_ts).strftime('%Y-%m-%d')
        if pub_ts else ''
    )

    # 用 dict.update() 原地补全，不存在的字段保持原摘要数据中的值作为回退
    video.update({
        'cid': d.get('cid', 0),               # 第一个分 P 的 CID（单 P 视频只有一个）
        'pubdate': pubdate_str,
        'duration': d.get('duration', 0),      # 单位：秒
        'description': d.get('desc', video.get('description', '')),  # 详情接口的简介更完整
        'view': stat.get('view', video.get('view', 0)),
        'like': stat.get('like', 0),
        'coin': stat.get('coin', 0),
        'favorite': stat.get('favorite', 0),
        'share': stat.get('share', 0),
        'reply': stat.get('reply', 0),
        'danmaku': stat.get('danmaku', video.get('danmaku', 0)),
        'tname': d.get('tname', video.get('tname', '')),  # 分区名以详情接口为准
    })

    return video


# ─────────────────────────────────────────────────────────────────────────────
# 主流程
# ─────────────────────────────────────────────────────────────────────────────

def main():
    """主爬取流程：关键词搜索 → 官方号投稿 → 详情补全 → 保存 JSON。

    分三个阶段（原因见模块顶部说明③）：
      1. 快速收集所有命中视频的 bvid（含搜索 + 官方号两路）
      2. 以 bvid 为 key 去重（原因见模块顶部说明②）
      3. 逐条补全详情后统一保存
    """
    signer = WbiSigner()

    # 用 dict 存储视频，key=bvid，自动实现去重（原因见模块顶部说明②）
    all_videos: dict[str, dict] = {}

    # ── 阶段 1a：关键词搜索 ──────────────────────────────────────────────────
    for kw in tqdm(config.SEARCH_KEYWORDS, desc="搜索关键词"):
        vids = search_by_keyword(signer, kw, config.MAX_PAGES_PER_KEYWORD)
        for v in vids:
            # 若 bvid 已存在，跳过（保留先命中的关键词记录）
            if v['bvid'] not in all_videos:
                all_videos[v['bvid']] = v
        print(f"  关键词 '{kw}': 新增 {sum(1 for v in vids if v['bvid'] in all_videos)} 条，"
              f"累计 {len(all_videos)} 条")

    # ── 阶段 1b：官方号投稿 ──────────────────────────────────────────────────
    for up in config.OFFICIAL_UIDS:
        uid = up['uid']
        name = up.get('name', str(uid))
        print(f"\n爬取官方号 [{name}] uid={uid} ...")
        vids = fetch_up_videos(signer, uid, config.MAX_VIDEOS_PER_UP)
        added = 0
        for v in vids:
            if v['bvid'] not in all_videos:
                all_videos[v['bvid']] = v
                added += 1
        print(f"  官方号 {name}: 新增 {added} 条，累计 {len(all_videos)} 条")

    # ── 阶段 2：详情补全 ─────────────────────────────────────────────────────
    videos = list(all_videos.values())
    print(f"\n共 {len(videos)} 个去重后视频，开始补全详情 ...")

    for v in tqdm(videos, desc="补全视频详情"):
        enrich_video_detail(signer, v)
        v['crawled_at'] = datetime.now().isoformat()  # 记录本条数据的实际爬取时间

        # 补全后短暂等待，view 接口比搜索接口宽松，1~2 秒已足够
        time.sleep(random.uniform(1.0, 2.0))

    # ── 阶段 3：保存 JSON ─────────────────────────────────────────────────────
    today = datetime.now().strftime('%Y%m%d')
    out_dir = Path(config.OUTPUT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)  # 目录不存在时自动创建

    # 按日期命名的快照文件（可保留历史版本）
    snapshot_path = out_dir / f'videos_{today}.json'
    with open(snapshot_path, 'w', encoding='utf-8') as f:
        json.dump(videos, f, ensure_ascii=False, indent=2)
    print(f"\n[OK] 快照已保存: {snapshot_path}")

    # latest 副本供下游脚本直接引用，无需感知日期
    # Windows 不支持普通用户创建符号链接，改用文件复制
    latest_path = out_dir / 'latest_snapshot.json'
    with open(latest_path, 'w', encoding='utf-8') as f:
        json.dump(videos, f, ensure_ascii=False, indent=2)
    print(f"[OK] 最新副本已保存: {latest_path}")

    # ── 统计摘要 ──────────────────────────────────────────────────────────────
    kw_count = sum(
        1 for v in videos if not v['source_keyword'].startswith('official:')
    )
    official_count = len(videos) - kw_count

    print(f"\n{'─' * 50}")
    print(f"[OK] 总共爬取 {len(videos)} 个 BNBU 相关视频")
    print(f"  关键词来源: {kw_count} 条")
    print(f"  官方号来源: {official_count} 条")
    print(f"{'─' * 50}")


if __name__ == '__main__':
    main()
